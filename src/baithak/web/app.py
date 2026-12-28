"""The web app: the same rehearsal as `baithak run`, for people who do not use a terminal.

It has no login, so it must only ever listen on this computer. Its buttons spend money and delete
notes, so it also refuses everything that comes from another website.
"""

from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from decimal import Decimal
from pathlib import Path
from typing import Annotated, Any

from fastapi import APIRouter, Depends, FastAPI, Request, Response
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import FileResponse, PlainTextResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.exceptions import HTTPException
from starlette.middleware.base import BaseHTTPMiddleware

from baithak import config, spending
from baithak.card import IdeaCard
from baithak.errors import BaithakError, Busy, NotThere
from baithak.llm.cost import show_rupees
from baithak.prepare import Pitch, calls_for_the_pitch
from baithak.rehearse import planned_calls
from baithak.report import words
from baithak.report.results import Results
from baithak.simulate.prompts import Language
from baithak.web import forms
from baithak.web.desk import UNKNOWN, Desk
from baithak.web.ideas import Idea, all_ideas, change_idea, find_idea, new_idea

HERE = Path(__file__).parent
THIS_COMPUTER = ("127.0.0.1", "localhost")

# Nothing on a page comes from another website, and no other website can show a page in a frame.
SAFE = {
    "Content-Security-Policy": (
        "default-src 'none'; style-src 'self'; script-src 'self'; font-src 'self'; "
        "img-src 'self'; connect-src 'self'; form-action 'self'; base-uri 'none'; "
        "frame-ancestors 'none'"
    ),
    "Referrer-Policy": "same-origin",
    "X-Content-Type-Options": "nosniff",
}

A_PAISA = Decimal("0.01")

# How many letters the notes on one answer can have.
NOTES = 3000

# What to ask before writing anything down. It says why, what happens to the notes, and that they
# can be taken back.
MAY_I_TAKE_NOTES: dict[Language, str] = {
    "english": "This is for a new business. Is it OK if I note down what you tell me? I will not "
    "write your name, and you can ask me to delete it any time.",
    "hinglish": "Yeh ek naye business ke liye hai. Aap jo batayenge, kya use note karna theek hai? "
    "Naam nahi likha jaayega, aur aap jab chahein use hatwa sakte hain.",
    "hindi": "यह एक नए बिज़नेस के लिए है। आप जो बताएँगे, क्या उसे नोट करना ठीक है? नाम नहीं लिखा जाएगा, "
    "और आप जब चाहें उसे हटवा सकते हैं।",
}
LANG = {"english": "en-IN", "hinglish": "hi-Latn", "hindi": "hi"}  # for screen readers

templates = Jinja2Templates(directory=HERE / "templates")
templates.env.globals.update(words=words, forms=forms, LANG=LANG)
templates.env.filters["when"] = lambda time: f"{time.day} {time:%B %Y, %H:%M}"
router = APIRouter()


def create_app(cap: Decimal) -> FastAPI:
    desk = Desk(cap)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        yield
        await desk.close()

    app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
    app.state.desk = desk
    app.include_router(router)
    app.mount("/static", StaticFiles(directory=HERE / "static"), name="static")
    app.add_exception_handler(BaithakError, explain)
    app.add_exception_handler(HTTPException, explain)
    app.add_exception_handler(Exception, explain)
    app.add_middleware(BaseHTTPMiddleware, dispatch=only_our_own_pages)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=THIS_COMPUTER, www_redirect=False)
    return app


async def only_our_own_pages(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    """Another website could send a form here. Browsers say which page a form came from."""
    ours = f"{request.url.scheme}://{request.headers.get('host')}"
    if request.method not in ("GET", "HEAD") and request.headers.get("origin") != ours:
        return PlainTextResponse("Refused, because this did not come from a Baithak page.", 403)
    response = await call_next(request)
    response.headers.update(SAFE)
    # Deleted notes should not come back with the browser's back button.
    pages = not request.url.path.startswith("/static/")
    response.headers["Cache-Control"] = "no-store" if pages else "no-cache"
    return response


async def explain(request: Request, error: Exception) -> Response:
    if isinstance(error, HTTPException):
        status, text = error.status_code, "This page does not exist."
    elif isinstance(error, BaithakError):
        status, text = 404 if isinstance(error, NotThere) else 400, str(error)
    else:
        status, text = 500, UNKNOWN
    return show(request, "problem.html", status, text=text)


def show(request: Request, page: str, status: int = 200, **given: Any) -> Response:
    return templates.TemplateResponse(request, page, given, status_code=status)


def go(path: str) -> Response:
    """After a form, so that reloading the next page does not send the form again."""
    return RedirectResponse(path, status_code=303)


async def the_idea(idea_id: str) -> Idea:
    return find_idea(idea_id)


async def the_desk(request: Request) -> Desk:
    return request.app.state.desk


OneIdea = Annotated[Idea, Depends(the_idea)]
TheDesk = Annotated[Desk, Depends(the_desk)]


def blocked() -> str:
    """Why no report can be made at the moment. Empty if nothing is in the way."""
    try:
        spending.check_prices(config.load_config())
        config.load_key(spending.KEY)
    except BaithakError as error:
        return str(error)
    return ""


@router.get("/")
async def home(request: Request, desk: TheDesk) -> Response:
    ideas = all_ideas()
    if not ideas:
        return _form(request, {}, first=True)
    return show(request, "home.html", ideas=ideas, desk=desk, blocked=blocked())


@router.get("/example")
async def example(request: Request) -> Response:
    return _report(request, _example())


@router.get("/new")
async def write_an_idea(request: Request) -> Response:
    return _form(request, {})


@router.post("/new")
async def save_a_new_idea(request: Request, desk: TheDesk) -> Response:
    typed = await _typed(request)
    card, problems = forms.read_card(typed)
    if card is None:
        return _form(request, typed, problems)
    return _look_for_the_wording(new_idea(card), desk)


@router.get("/ideas/{idea_id}")
async def where_it_stands(request: Request, idea: OneIdea, desk: TheDesk) -> Response:
    if job := desk.running(idea):
        return show(request, "progress.html", idea=idea, said=job.said)
    ready = idea.has_a_current_report and not idea.stopped_halfway and not desk.problem(idea)
    return go(f"/ideas/{idea.id}/{'report' if ready else 'wording'}")


@router.get("/ideas/{idea_id}/progress")
async def progress(request: Request, idea: OneIdea, desk: TheDesk) -> Response:
    """The page asks for this every second, and leaves when the work is over."""
    if job := desk.running(idea):
        return show(request, "_steps.html", said=job.said)
    return Response(headers={"HX-Redirect": f"/ideas/{idea.id}"})


@router.get("/ideas/{idea_id}/idea")
async def the_card(request: Request, idea: OneIdea, desk: TheDesk) -> Response:
    if desk.running(idea):
        return go(f"/ideas/{idea.id}")
    return _form(request, forms.as_typed(idea.card), idea=idea)


@router.post("/ideas/{idea_id}/idea")
async def change_the_card(request: Request, idea: OneIdea, desk: TheDesk) -> Response:
    typed = await _typed(request)
    card, problems = forms.read_card(typed)
    if desk.running(idea):
        problems["busy"] = "Baithak is working on this idea. Save it again in a few seconds."
    if card is None or problems:
        return _form(request, typed, problems, idea=idea)
    changed = change_idea(idea, card)
    if changed.pitch:
        return go(f"/ideas/{idea.id}/wording")
    return _look_for_the_wording(changed, desk)


@router.get("/ideas/{idea_id}/wording")
async def the_wording(request: Request, idea: OneIdea, desk: TheDesk) -> Response:
    if desk.running(idea):
        return go(f"/ideas/{idea.id}")
    return _wording(request, idea, desk, idea.pitch or _own_words(idea.card))


@router.post("/ideas/{idea_id}/wording")
async def start(request: Request, idea: OneIdea, desk: TheDesk) -> Response:
    if desk.running(idea):
        return go(f"/ideas/{idea.id}")
    given = await _typed(request)
    typed = {name: forms.one_line(given.get(name)) for name in Pitch.model_fields}
    longest = {**forms.LONGEST, "where": 2 * forms.LONGEST["city"]}
    problems = forms.too_long(typed, longest)
    problems |= {name: forms.EMPTY for name, text in typed.items() if not text}
    if problems:
        return _wording(request, idea, desk, Pitch.model_construct(**typed), problems)
    pitch = Pitch(**typed)
    idea.save_pitch(pitch)
    try:
        desk.make_report(idea, pitch)
    except Busy as error:
        return _wording(request, idea, desk, pitch, busy=str(error))
    return go(f"/ideas/{idea.id}")


@router.post("/ideas/{idea_id}/reword")
async def look_for_the_wording(idea: OneIdea, desk: TheDesk) -> Response:
    return _look_for_the_wording(idea, desk)


@router.get("/ideas/{idea_id}/report")
async def the_report(request: Request, idea: OneIdea) -> Response:
    results = idea.report
    if results is None:
        return go(f"/ideas/{idea.id}")
    return _report(request, results, idea)


@router.get("/ideas/{idea_id}/report.md")
async def the_report_as_text(idea: OneIdea) -> Response:
    if idea.report_folder is None:
        raise NotThere("This idea has no report yet.")
    return FileResponse(
        idea.report_folder / "report.md",
        media_type="text/markdown; charset=utf-8",
        filename="baithak-simulated-report.md",
    )


@router.get("/ideas/{idea_id}/people")
async def ask_people(request: Request, idea: OneIdea) -> Response:
    return _people(request, idea, {}, {})


@router.post("/ideas/{idea_id}/people")
async def save_what_somebody_said(request: Request, idea: OneIdea) -> Response:
    form = await request.form()
    texts = {name: str(form.get(name) or "") for name in ("put_off", "names")}
    questions, said = ([str(one) for one in form.getlist(name)] for name in ("question", "said"))
    answers = list(zip(questions, said, strict=False))
    problems = forms.too_long(texts, dict.fromkeys(texts, NOTES))
    if any(len(answer) > NOTES for answer in said):
        problems["said"] = f"Please keep each answer under {NOTES} letters."
    if not forms.one_line(" ".join([*said, texts["put_off"]])):
        problems["said"] = "Write down at least one thing they said."
    if form.get("consent") != "yes":
        problems["consent"] = "Keep notes only if they agreed. If they did not, leave this page."
    if problems:
        return _people(request, idea, {**texts, "said": said, **_ticked(form)}, problems)
    names = [name for part in texts["names"].split(",") for name in forms.lines_of(part)]
    idea.add_interview(answers, forms.lines_of(texts["put_off"]), names)
    return go(f"/ideas/{idea.id}/people#heard")


@router.post("/ideas/{idea_id}/people/{name}/delete")
async def delete_what_somebody_said(idea: OneIdea, name: str) -> Response:
    idea.delete_interview(name)
    return go(f"/ideas/{idea.id}/people#heard")


@router.get("/ideas/{idea_id}/delete")
async def ask_before_deleting(request: Request, idea: OneIdea) -> Response:
    return show(request, "delete.html", idea=idea)


@router.post("/ideas/{idea_id}/delete")
async def delete(idea: OneIdea, desk: TheDesk) -> Response:
    if desk.running(idea):
        raise Busy("Baithak is working on this idea. Delete it when the report is done.")
    idea.delete()
    return go("/")


def _form(
    request: Request,
    typed: dict[str, str],
    problems: dict[str, str] | None = None,
    *,
    idea: Idea | None = None,
    first: bool = False,
) -> Response:
    settings = config.load_config()
    likely = spending.likely_cost(settings, calls_for_the_pitch(settings))
    return show(
        request,
        "form.html",
        422 if problems else 200,
        typed=typed,
        problems=problems or {},
        idea=idea,
        first=first,
        blocked=blocked(),
        likely="less than 1 paisa" if likely < A_PAISA else f"about {show_rupees(likely)}",
    )


def _wording(
    request: Request,
    idea: Idea,
    desk: Desk,
    pitch: Pitch,
    problems: dict[str, str] | None = None,
    busy: str = "",
) -> Response:
    settings = config.load_config()
    planned = planned_calls(settings, pitch)
    return show(
        request,
        "wording.html",
        409 if busy else 422 if problems else 200,
        idea=idea,
        typed=pitch.model_dump(),
        problems=problems or {},
        own_words=idea.pitch is None,
        went_wrong=busy or desk.problem(idea),
        stopped=idea.stopped_halfway,
        blocked=blocked(),
        calls=sum(group.count for group in planned),
        likely=show_rupees(spending.likely_cost(settings, planned)),
        cap=show_rupees(desk.cap),
    )


def _report(request: Request, results: Results, idea: Idea | None = None) -> Response:
    names = {one.letter: one.name for one in results.concerns}
    return show(request, "report.html", results=results, names=names, idea=idea)


def _people(
    request: Request, idea: Idea, typed: dict[str, Any], problems: dict[str, str]
) -> Response:
    results = idea.report
    if results is None:
        return go(f"/ideas/{idea.id}")
    return show(
        request,
        "people.html",
        422 if problems else 200,
        idea=idea,
        guide=results.interview,
        may_i=MAY_I_TAKE_NOTES[results.card.language],
        lang=LANG[results.card.language],
        typed=typed,
        problems=problems,
        longest=NOTES,
    )


def _look_for_the_wording(idea: Idea, desk: Desk) -> Response:
    """If this cannot start now, the next page shows the founder's own words instead."""
    if not blocked():
        try:
            desk.find_wording(idea)
        except Busy:
            return go(f"/ideas/{idea.id}/wording")
    return go(f"/ideas/{idea.id}")


def _own_words(card: IdeaCard) -> Pitch:
    return Pitch(
        what_it_is=card.what_it_is, price=card.plain_price, where=card.where, channel=card.channel
    )


def _example() -> Results:
    """A real run on a made-up business, so that people can look before they spend anything."""
    return Results.model_validate_json((HERE / "example.json").read_text("utf-8"))


async def _typed(request: Request) -> dict[str, str]:
    return {name: str(value) for name, value in (await request.form()).items()}


def _ticked(form: Any) -> dict[str, str]:
    return {"consent": "yes"} if form.get("consent") == "yes" else {}
