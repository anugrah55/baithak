<div align="center">

<p><img src="docs/banner.webp" width="100%" alt="Baithak, Indian founders ke liye rehearsal ki jagah. Ek steel ka tiffin box, jis par idea likha hai, chhoti si mez par rakha hai. Aas-paas laal dashed bubbles sawaal pooch rahe hain. Dhurrie par chai ke paanch glass rakhe hain, har asli insaan ke liye ek."></p>

**Mushkil sawaalon ki practice yahan kijiye, asli customer ke poochhne se pehle.**

<em>Pehle baithak, phir bazaar.</em>

[English](README.md) · **Hinglish**

[Shuru kaise karein](#-shuru-kaise-karein) · [Example report](docs/example-report.md) · [Kya yeh kaam karta hai?](README.md#-does-it-work)

</div>

## ⚡ Yeh kya hai

Baithak naye founders ke liye rehearsal ki jagah hai. Apna idea aur price likhiye, aur jaaniye ki asli logon se kya check karna hai.

> **Aap dete hain:** kya bechna hai, price, sheher, aur kiske liye hai.
>
> **Aapko milta hai:** paanch risky baatein aur har ek ka sasta test, 30 tak objections, aur asli logon se poochhne ke liye paanch sawaal, Hinglish, Hindi ya English mein.

**Yeh jyotish nahi hai.** Sab kuch AI likhta hai, kisi asli insaan se nahi poochha jaata. "70% log khareedenge" jaisa number yahan kabhi nahi milega. Customers ke baare mein AI jo sochta hai, us par hamesha "simulated" likha hota hai.

**Humne nakli customers ki bheed bhi test ki, aur woh haar gayi.** Usi AI se ek seedha sawaal poochhne par, 60 simulated logon se zyada asli objections mile. Isliye Baithak seedha sawaal hi poochhta hai. [Numbers yahan hain](README.md#-does-it-work).

## 🎬 Dekhiye

<div align="center">

<p><img src="docs/tour.webp" width="100%" alt="Paanch steps ka tour: idea likhna, wording check karna, report banana, dekhna ki logon ko kya khatak sakta hai (simulated), aur phir paanch asli logon se poochhna."></p>

<sub>Asli app, ek banaye hue tiffin business ke saath. Jawab AI ke apne hain, ek asli run se, bas thode tez chalaye gaye hain.</sub>

</div>

## 🔄 Kaise chalta hai

1. **Aap idea likhte hain.** Kuch saaf na ho, jaise price ke saath "per month" na likha ho, to Baithak paisa kharch karne se pehle poochh leta hai.
2. **AI use seedhe shabdon mein likhta hai.** "Best" aur "tasty" jaisi tareef hat jaati hai. Aap wording dekhte hain aur kuch bhi badal sakte hain.
3. **AI se teen baar poochha jaata hai ki log mana kyun karenge.** Har baar woh das kaaran, jo sabse zyada mumkin lagte hain. Sirf dharm, jaati ya community waali lines hata di jaati hain, aur report batati hai ki kitni. Isliye khaane-peene ke niyam jaisi baatein aap khud poochhiye.
4. **Phir paanch risky baatein chuni jaati hain,** aur har ek ka sasta test, jo aap isi hafte kar sakte hain.
5. **Aap paanch asli logon se poochhte hain.** Kisse milna hai, kaise poochhna hai, aur paanch sawaal, sab likha milta hai. Notes aapke computer par hi rehte hain, aur koi AI unhe nahi padhta.

## 🚀 Shuru kaise karein

Do cheezein chahiye: [uv](https://docs.astral.sh/uv/getting-started/installation/) aur ek [Sarvam API key](https://indus.sarvam.ai/key-management). Example report bina key ke bhi khulti hai.

```bash
git clone https://github.com/anugrah55/baithak.git
cd baithak
uv sync
cp .env.example .env      # .env kholiye aur apni key daaliye
uv run baithak web        # browser mein khul jaayega
```

Nayi report mein lagbhag das second aur lagbhag ₹0.14 lagte hain. Kharcha pehle dikhaya jaata hai.

> [!IMPORTANT]
> `config/prices.yaml` ke prices 31 December 2026 tak ke hain. Uske baad Baithak tab tak paisa kharch nahi karega, jab tak koi Sarvam ki price list dekh kar woh file update na kare.

## 🔒 Dhyan rakhiye

- **Aapka idea Sarvam ke paas jaata hai,** jo AI service hai. Asli logon se baat karke aap jo notes likhte hain, woh kahin nahi jaate.
- **Pehle poochhiye, phir likhiye.** Notes tabhi save hote hain jab aap tick karein ki saamne wale ne haan kaha. Phone number, email aur UPI id apne aap hat jaate hain. Naam bhi, agar aap bata dein.
- **Yeh sirf aapke computer par chalta hai.** Ismein login nahi hai, isliye ise internet par mat daaliye.
- **Kisi asli founder ne ise abhi tak try nahi kiya hai.**

Baaki sab, jaise commands, privacy aur code, [English README](README.md) mein hai.

Copyright © 2026 Anugrah. All rights reserved. [LICENSE](LICENSE) dekhiye.
