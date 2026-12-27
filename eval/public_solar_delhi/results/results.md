# Evaluation of public_solar_delhi

> Simulated. A language model wrote every answer and quote here. This is not market research, and no quote may be used as a testimonial or review.

Made on 27 December 2026. The model calls cost ₹7.03 with GST.

Gate for M1: FAILED
- public_cup_lucknow: over 3 runs the swarm found 15, baseline A 17 and baseline B 16.
- The owner has checked 0 rows of public_cup_lucknow so far. At least 18 are needed before this counts as checked.
- public_millet_delhi: over 3 runs the swarm found 11, baseline A 22 and baseline B 12.
- The owner has checked 0 rows of public_millet_delhi so far. At least 18 are needed before this counts as checked.
- The real objections come from public sources, not from interviews about these ideas.
- Do not start M2. First look at which real objections the swarm missed. Do not change the scoring to make it pass.

## Results

| System | Found, of 14 | Recall@10 | Precision@10 | Also worth asking |
|---|---|---|---|---|
| Swarm | 5, 5, 3 | 31% (21% to 36%) | 43% (30% to 50%) | 16 of 16 |
| Baseline A, just ask | 5, 6, 5 | 38% (36% to 43%) | 53% (50% to 60%) | 11 of 11 |
| Baseline B, no personas | 2, 4, 4 | 24% (14% to 29%) | 33% (20% to 40%) | 15 of 15 |

- Found: how many of the 14 real objections were in the ten guesses of runs 1 to 3. Recall is that number out of 14, and precision is that number out of 10. Both show the mean and, in brackets, the range.
- Also worth asking: guesses that match nothing real, but were marked as worth asking.
- With 10 guesses, the best possible recall is 71%.

90 rows are marked, 0 of them by the owner. The marks or the judge saw a match in 66 of them, and they agreed on 38 of those.

## The real objections

In our own words, from public sources. Nobody was interviewed about this idea.

- <https://www.ceew.in/sites/default/files/CEEW-Scaling-Rooftop-Solar-Report-17July19.pdf>

|  | Real objection | Swarm | Baseline A, just ask | Baseline B, no personas |
|---|---|---|---|---|
| 1 | I do not know enough about rooftop solar | 1 of 3 runs | 0 of 3 runs | 0 of 3 runs |
| 2 | I do not know which solar company I can trust | 3 of 3 runs | 1 of 3 runs | 2 of 3 runs |
| 3 | I doubt that the system will work as well as they say | 3 of 3 runs | 3 of 3 runs | 3 of 3 runs |
| 4 | I do not know the steps for getting it installed | 0 of 3 runs | 0 of 3 runs | 0 of 3 runs |
| 5 | It costs too much money at the start | 3 of 3 runs | 3 of 3 runs | 3 of 3 runs |
| 6 | It would save too little on my electricity bill | 0 of 3 runs | 0 of 3 runs | 0 of 3 runs |
| 7 | It ties up my roof for many years | 1 of 3 runs | 0 of 3 runs | 0 of 3 runs |
| 8 | It takes too many years to earn the money back | 1 of 3 runs | 3 of 3 runs | 0 of 3 runs |
| 9 | The interest on a loan for it is too high | 0 of 3 runs | 0 of 3 runs | 0 of 3 runs |
| 10 | The government subsidy takes too long to arrive | 0 of 3 runs | 0 of 3 runs | 0 of 3 runs |
| 11 | My electricity bill is small anyway, so I do not need it | 0 of 3 runs | 0 of 3 runs | 0 of 3 runs |
| 12 | It does not give power during a power cut | 0 of 3 runs | 2 of 3 runs | 0 of 3 runs |
| 13 | Upkeep would cost more money later on | 1 of 3 runs | 3 of 3 runs | 2 of 3 runs |
| 14 | The power company takes too long to approve it | 0 of 3 runs | 1 of 3 runs | 0 of 3 runs |

## Guesses marked as worth asking

- Customers are unsure how long panels will last on their existing older roof structures. (Swarm)
- Customers worry that drilling holes into their flat roof to mount panels will cause leaks or structural weakness. (Baseline A, just ask)
- Customers worry that drilling holes into the roof to install panels might cause leaks or structural weakness. (Baseline A, just ask)
- Customers worry that buying directly might mean missing out on central or state government subsidies that lower the true cost. (Baseline A, just ask)
- Customers find coordinating a site visit, getting family members home, and dealing with construction noise disruptive to daily routines. (Baseline A, just ask)
- Customers cannot make such a large purchase alone and must consult their spouse, parents, or other elders first. (Swarm)
- Customers worry that it is unclear who will handle repairs if panels break and that finding a reliable local technician is difficult. (Swarm)
- Customers need a spouse, elder, or wider family to agree to the purchase, but that approval is uncertain or hard to obtain. (Swarm)
- Customers worry the housing society committee or neighbors might complain about the ugly look of the panels or block the installation. (Baseline A, just ask)
- Customers find the process of booking online or by phone and then scheduling a home visit feels like a complicated hassle. (Baseline B, no personas)
- Customers fear installation and maintenance workers might disturb their quiet routines, hobbies, or personal space on the roof. (Swarm)
- Customers feel the online or phone booking process seems unclear and raises fears of being scammed. (Baseline B, no personas)
- Customers find the process of booking via phone or website is confusing, unfamiliar, or feels like a potential fraud. (Swarm)
- Customers feel transferring such a large amount via bank at once feels risky to the buyer. (Baseline B, no personas)
- Customers feel allowing an unknown person booked online to enter the home and access the roof feels unsafe. (Baseline B, no personas)
- Customers fear the company might ignore them for future repairs or maintenance after the installation is complete. (Baseline B, no personas)
- Customers feel booking via website or phone and having someone come home feels like an unfamiliar and bothersome process. (Baseline B, no personas)
- Customers feel coordinating a site visit and booking through the website or phone is an annoying hassle. (Baseline B, no personas)
- Customers find making a large bank transfer requires navigating complex paperwork and bank processes, which feels risky without a secure payment gateway or escrow. (Baseline A, just ask)
- Customers feel booking through a website or phone is risky because unknown people will visit the home, raising safety and fraud concerns. (Baseline B, no personas)
- Customers worry who will climb onto the roof for future repairs, how often it will be needed, or that it will disturb daily routines and schedules. (Swarm)
- Customers fear adding heavy panels to the roof might cause leaks or structural damage, leading to expensive repairs down the line. (Baseline A, just ask)
- Customers must make spending decisions jointly with a spouse or other family members who may not agree. (Swarm)
- Customers worry the old roof might not be strong enough to support the weight of the panels and could get damaged. (Baseline B, no personas)
- Customers are unsure how many years the panels will actually last given the harsh local weather conditions. (Baseline B, no personas)
- Customers need family approval and consensus from family members or elders before proceeding with a large expense. (Swarm)
- Customers prefer to pay in cash and find transferring such a large sum to a bank account difficult or impossible. (Swarm)
- Customers fear that paying via bank transfer or online methods will lead to fraud or make recovering money difficult. (Swarm)
- Customers worry the housing society committee or RWA might reject the installation due to aesthetic rules or structural concerns, blocking the project entirely. (Baseline A, just ask)
- Customers are put off by the high dust and rain maintenance because heavy dust and rain in Delhi will require frequent cleaning and create ongoing hassle. (Baseline B, no personas)
- Customers lack personal time for maintenance because their busy schedules, long work shifts, or time away at sea make it hard to find time for cleaning or upkeep. (Swarm)
- Customers find having a stranger visit the house to inspect the roof inconvenient and it raises privacy worries for working families. (Baseline A, just ask)
- Customers are put off by aesthetics and neighbor complaints because neighbors might complain about the look of the panels, potentially causing disputes and reducing the pleasantness of the home. (Baseline A, just ask)
- Customers worry about who will clean and maintain the panels regularly in a dusty and rainy environment. (Baseline B, no personas)
- Customers find the process of booking online or by phone confusing and hard to manage. (Swarm)
- Customers feel that making a large bank transfer is risky, and there is fear of fraud or a lack of transaction clarity. (Swarm)
- Customers fear installing panels might damage the roof's waterproofing or structure, leading to repair costs. (Baseline B, no personas)
- Customers prefer to pay in cash and find a large bank transfer difficult or uncomfortable. (Swarm)
- Customers see that Delhi's dust and rain will require frequent cleaning and maintenance, which is a hassle. (Swarm)
- Customers worry that panels might break due to weather and warranty claims will take too long or be denied. (Baseline B, no personas)
- Customers fear the old roof structure might not be strong enough to hold the weight of the panels and repairs. (Baseline B, no personas)
- Customers fear the local housing society or RWA might forbid external alterations to the roof, blocking the installation entirely. (Baseline A, just ask)

---

Simulated people are based on Nemotron-Personas-India by NVIDIA (https://huggingface.co/datasets/nvidia/Nemotron-Personas-India), licensed under CC BY 4.0 (https://creativecommons.org/licenses/by/4.0/). Changes: names and hints of religion or caste were removed, and money details were added.
