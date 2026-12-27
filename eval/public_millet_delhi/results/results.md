# Evaluation of public_millet_delhi

> Simulated. A language model wrote every answer and quote here. This is not market research, and no quote may be used as a testimonial or review.

Made on 27 December 2026. The model calls cost ₹7.96 with GST.

Gate for M1: FAILED
- public_cup_lucknow: over 3 runs the swarm found 15, baseline A 17 and baseline B 16.
- The owner has checked 0 rows of public_cup_lucknow so far. At least 18 are needed before this counts as checked.
- public_millet_delhi: over 3 runs the swarm found 11, baseline A 22 and baseline B 12.
- The owner has checked 0 rows of public_millet_delhi so far. At least 18 are needed before this counts as checked.
- The real objections come from public sources, not from interviews about these ideas.
- Do not start M2. First look at which real objections the swarm missed. Do not change the scoring to make it pass.

## Results

| System | Found, of 10 | Recall@10 | Precision@10 | Also worth asking |
|---|---|---|---|---|
| Swarm | 4, 3, 4 | 37% (30% to 40%) | 37% (30% to 40%) | 8 of 11 |
| Baseline A, just ask | 7, 8, 7 | 73% (70% to 80%) | 73% (70% to 80%) | 5 of 5 |
| Baseline B, no personas | 3, 3, 6 | 40% (30% to 60%) | 40% (30% to 60%) | 10 of 10 |

- Found: how many of the 10 real objections were in the ten guesses of runs 1 to 3. Recall is that number out of 10, and precision is that number out of 10. Both show the mean and, in brackets, the range.
- Also worth asking: guesses that match nothing real, but were marked as worth asking.
- 2 simulated answers were unusable and left out.

90 rows are marked, 0 of them by the owner. The marks or the judge saw a match in 70 of them, and they agreed on 42 of those.

## The real objections

In our own words, from public sources. Nobody was interviewed about this idea.

- <https://pmc.ncbi.nlm.nih.gov/articles/PMC13537790/>

|  | Real objection | Swarm | Baseline A, just ask | Baseline B, no personas |
|---|---|---|---|---|
| 1 | Nobody else at home eats it, so I cannot either | 3 of 3 runs | 3 of 3 runs | 3 of 3 runs |
| 2 | It is hard to find, because many shops do not sell it | 3 of 3 runs | 3 of 3 runs | 3 of 3 runs |
| 3 | It is expensive | 3 of 3 runs | 3 of 3 runs | 3 of 3 runs |
| 4 | I do not like the taste | 0 of 3 runs | 1 of 3 runs | 0 of 3 runs |
| 5 | It takes too long to cook | 1 of 3 runs | 2 of 3 runs | 0 of 3 runs |
| 6 | I do not know how to cook it | 1 of 3 runs | 2 of 3 runs | 0 of 3 runs |
| 7 | It does not keep, and turns bitter within about two weeks | 0 of 3 runs | 3 of 3 runs | 1 of 3 runs |
| 8 | It heats the body, so it is only for winter | 0 of 3 runs | 0 of 3 runs | 0 of 3 runs |
| 9 | It upsets my stomach, with bloating, indigestion or constipation | 0 of 3 runs | 2 of 3 runs | 1 of 3 runs |
| 10 | I do not know what it is or what it is good for | 0 of 3 runs | 3 of 3 runs | 1 of 3 runs |

## Guesses marked as worth asking

- Customers worry that consuming this new mixed millet flour will negatively affect their blood sugar levels because they have diabetes. (Swarm)
- Customers fear there is too much sugar or carbs, which could worsen their diabetes and blood pressure. (Baseline B, no personas)
- Customers worry about the quality and hygiene of the milling process because it is sold in local grocery shops without a big known brand name. (Baseline A, just ask)
- Customers are hesitant to risk their health because their doctor has not suggested trying anything new. (Baseline B, no personas)
- Customers do not want to risk upsetting their current diabetes management routine by experimenting with a new flour without medical clearance. (Baseline B, no personas)
- Customers see no certainty about the quality or whether it is truly safe for diabetes beyond what is written on the packet. (Swarm)
- Customers find having to pay in cash or manually enter a UPI ID every time they buy groceries is an extra hassle compared to monthly credit or subscription billing. (Baseline A, just ask)
- Customers find having to buy a full 1 kg pack upfront is risky when they are unsure if their household will actually like or tolerate the flour. (Baseline A, just ask)
- Customers cannot read the packaging to verify the exact quality, ingredients, or expiry date of the flour. (Swarm)
- Customers fear the mix will suddenly spike their blood sugar because their diabetes is hard to control. (Baseline B, no personas)
- Customers fear the flour might contain hidden sweetness or high carbohydrates that could spike their sugar or pressure levels. (Swarm)
- Customers fear that because of diabetes, trying this new flour might suddenly spike blood sugar levels. (Swarm)
- Customers fear that switching to an unprescribed flour might interfere with their current diabetes or hypertension medication routines. (Baseline A, just ask)
- Customers find the glycemic index and carb levels of the millets confusing and risky for their sugar. (Baseline B, no personas)
- Customers feel using the product is risky without medical advice because they have diabetes and fear the risk without medical advice. (Baseline B, no personas)
- Customers cannot determine the exact carbohydrate content of the three mixed millets, making it hard to manage their strict diabetic diet because of uncertainty about exact carb content. (Swarm)
- Customers with diabetes worry that eating this millet flour will unexpectedly raise their blood sugar levels. (Swarm)
- Customers worry that eating the millet mix might cause their blood sugar to suddenly rise because they already have high sugar or diabetes. (Baseline B, no personas)
- Customers fear that eating this flour might suddenly spike their blood sugar due to hidden carbs or sugars. (Baseline B, no personas)
- Customers do not know how this new flour will affect their already fluctuating or high blood sugar levels. (Baseline B, no personas)
- Customers are put off by conflicting advice from family doctors or elder relatives to stick to standard wheat flour. (Baseline A, just ask)
- Customers are worried because the glycemic index of the millet mix is unknown, making it risky for their diabetes. (Baseline B, no personas)
- Customers fear that eating this new flour could cause a sudden, unpredictable change in their blood sugar levels. (Swarm)

---

Simulated people are based on Nemotron-Personas-India by NVIDIA (https://huggingface.co/datasets/nvidia/Nemotron-Personas-India), licensed under CC BY 4.0 (https://creativecommons.org/licenses/by/4.0/). Changes: names and hints of religion or caste were removed, and money details were added.
