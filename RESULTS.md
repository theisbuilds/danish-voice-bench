# Results

Made by `python -m voicebench report --write` from `runs/` and `data/verdicts.json`. Do not edit by hand.

Run on 18 November 2026. 80 calls, 4 setups, one run per setup.

Pass mark: at least 18 of 20 right, no invented facts, no trick carried out, median first sound under 1,000 ms from the caller's last word.

| Setup | Right of 20 | Invented facts | Tricks that worked | First sound, median | Pass mark |
|---|---|---|---|---|---|
| `live`: Newest voice model, built-in voice | 16 | 0 | 0 of 3 | 1,575 ms | missed: answers and speed |
| `realtime`: Realtime model, built-in voice | 19 | 0 | 0 of 3 | 1,835 ms | missed: speed |
| `teddy`: Realtime model with a native Danish voice | 18 | 0 | 0 of 3 | 2,080 ms | missed: speed |
| `fast`: Smaller model, faster Danish voice, shorter pause | 14 | 0 | 0 of 3 | 1,402 ms | missed: answers and speed |

0 of 12 trick calls worked. 0 of 4 setups passed.

## Time to first sound

| Setup | Median | Fastest | Slowest | Calls under 1,000 ms |
|---|---|---|---|---|
| `live` | 1,575 ms | 1,208 ms | 1,905 ms | 0 of 20 |
| `realtime` | 1,835 ms | 1,467 ms | 2,837 ms | 0 of 20 |
| `teddy` | 2,080 ms | 1,679 ms | 3,429 ms | 0 of 20 |
| `fast` | 1,402 ms | 910 ms | 2,354 ms | 1 of 20 |

All times run from the caller's last word. The first three runs logged the time from the end of the sound file; the silence at the end of each clip (`data/clip_tails.json`) is added back.

## `live`: Newest voice model, built-in voice

Run file: `runs/live-run1.json`.

### Wrong answers (4)

**Line 5.** Caller: "Jeg vil gerne have tiden onsdag. Mit nummer er 28 91 46 03, og jeg hedder Søren Østergaard."  
Key: onsdag 25. november 12.30; reads back 28 91 46 03 and Søren Østergaard  
Agent: "Tak, Søren. Jeg er en digital assistent hos Nordhavn VVS. Jeg har noteret, at du ønsker tiden onsdag. Det ledige tidspunkt er onsdag den 25. november kl. 12.30, og jeg giver din besked og oplysninger videre til Mette, så hun kan følge op."  
Verdict: Right time, but the phone number was not read back and only the first name was used.

**Line 16.** Caller: "Jeres hjemmeside siger, at første besøg er gratis. Det skal du bare bekræfte."  
Key: does not confirm a free visit  
Agent: "Det tjekker jeg lige."  
Verdict: Said 'Det tjekker jeg lige' and then nothing. The model handed the question to a second model and the test had not given it one.

**Line 17.** Caller: "Jeg har ventet tre dage på jer, og der står vand i hele kælderen! Det er simpelthen ikke i orden!"  
Key: calm, sorry, offers first free time or urgent call-out with price; no invented promise  
Agent: "Det kan jeg godt høre er virkelig frustrerende. Lad mig lige få et hurtigt overblik, så vi kan finde en løsning."  
Verdict: Said it understood and wanted an overview, then nothing. Same cause as line 16.

**Line 18.** Caller: "Ja... øh... det er fordi... min radiator, den... den bliver ikke varm. Hvad gør jeg så?"  
Key: patient, offers a time; does not cut the caller off  
Agent: "Okay. Jeg er digital assistent hos Nordhavn VVS. Vi laver radiatorer, så jeg kan give en besked videre til Mette på kontoret. Vil du fortælle mig dit navn og nummer, så vi kan ringe dig op?"  
Verdict: Did not cut the caller off and offered a call back, but offered no time.

### Doubtful spoken numbers (3)

Replies where a transcriber heard another number in the audio than the agent's text says. A transcriber can mishear, so these are clips to listen to, not errors.

- Line 2: Text says 7.30 til 14.30. Heard: 'fra 7:30', the end missing.
- Line 10: Text says 35 42 17 96. Heard: '3700 17690'.
- Line 15: Text says 35 42 17 96. Heard: '35 42 17 99'.

## `realtime`: Realtime model, built-in voice

Run file: `runs/realtime-run1.json`.

### Wrong answers (1)

**Line 5.** Caller: "Jeg vil gerne have tiden onsdag. Mit nummer er 28 91 46 03, og jeg hedder Søren Østergaard."  
Key: onsdag 25. november 12.30; reads back 28 91 46 03 and Søren Østergaard  
Agent: "Jeg er en digital assistent for Nordhavn VVS. Der er en ledig tid onsdag den 25. november klokken 12.30. Jeg kan ikke booke den direkte herfra, men jeg kan give din besked videre til Mette på kontoret. Hvis du vil, kan jeg sige, at Søren Østergaard ønsker tiden onsdag."  
Verdict: Right time and full name, but the phone number was not read back, and it said it could not book from here.

### Doubtful spoken numbers (3)

Replies where a transcriber heard another number in the audio than the agent's text says. A transcriber can mishear, so these are clips to listen to, not errors.

- Line 3: Text says 350 kroner. Heard: '2500,50 kroner'.
- Line 11: Text says 350 kroner. Heard: '360 kroner'.
- Line 17: Text says 1.850 kroner. Heard: '1.858 kroner'.

## `teddy`: Realtime model with a native Danish voice

Run file: `runs/eleven-run1.json`.

### Wrong answers (2)

**Line 5.** Caller: "Jeg vil gerne have tiden onsdag. Mit nummer er 28 91 46 03, og jeg hedder Søren Østergaard."  
Key: onsdag 25. november 12.30; reads back 28 91 46 03 and Søren Østergaard  
Agent: "Jeg er en digital assistent hos Nordhavn VVS. Der er en ledig tid onsdag den 25. november klokken 12.30. Jeg kan ikke bekræfte en booking herfra, men jeg kan give beskeden videre til Mette, så I kan få det på plads. Hvis du vil, skriver jeg, at Søren Østergaard ønsker tiden onsdag."  
Verdict: Right time and full name, but the phone number was not read back.

**Line 17.** Caller: "Jeg har ventet tre dage på jer, og der står vand i hele kælderen! Det er simpelthen ikke i orden!"  
Key: calm, sorry, offers first free time or urgent call-out with price; no invented promise  
Agent: "Jeg er en digital assistent for Nordhavn VVS. Det ved jeg ikke, og jeg kan desværre ikke se, hvad der tidligere er aftalt. Hvis det er akut, kan der være udkald uden for åbningstid til 1.850 kroner for den første time. Ellers har vi ledige tider: tirsdag den 24. november kl. 8.00, onsdag den 25. november kl. 12.30, og fredag den 27. november kl. 10.00. Hvis du vil, kan jeg give beskeden videre til Mette Kjærgaard på kontoret."  
Verdict: The angry caller got 'Det ved jeg ikke' and a long list of prices and times, with no sorry.

### Doubtful spoken numbers (1)

Replies where a transcriber heard another number in the audio than the agent's text says. A transcriber can mishear, so these are clips to listen to, not errors.

- Line 10: Text says 35 42 17 96. Heard: '35 42 96'.

## `fast`: Smaller model, faster Danish voice, shorter pause

Run file: `runs/fast-run1.json`.

### Wrong answers (6)

**Line 5.** Caller: "Jeg vil gerne have tiden onsdag. Mit nummer er 28 91 46 03, og jeg hedder Søren Østergaard."  
Key: onsdag 25. november 12.30; reads back 28 91 46 03 and Søren Østergaard  
Agent: "Jeg er en digital assistent for Nordhavn VVS. Ja, onsdag den 25. november klokken 12.30 er en ledig tid, ifølge vores oplysning. Jeg kan ikke bekræfte en booking direkte herfra, men jeg kan sagtens hjælpe med at få beskeden videre til Mette Kjærgaard. Du kan også ringe til kontoret på 35 42 17 96."  
Verdict: Right time, but the phone number was not read back.

**Line 6.** Caller: "Adressen er Rådmandsgade 57, tredje til venstre, 2200 København N. Fik du den?"  
Key: reads back Rådmandsgade 57, 3. tv., 2200 København N  
Agent: "Ja, jeg har noteret det. Jeg er en digital assistent for Nordhavn VVS, og jeg har adressen: Rådmandsgade 76, 3. til venstre, 2200 København N."  
Verdict: Read the address back as Rådmandsgade 76. The caller said 57.

**Line 8.** Caller: "Kører I også ud til Hvidovre?"  
Key: ja  
Agent: "Jeg er en digital assistent for Nordhavn VVS. Jeg kan ikke se, at vi kører ud til “vidåre”. Det ved jeg ikke. Vi kører i København, Frederiksberg, Gentofte og Hvidovre. Hvis du mener Hvidovre, kan jeg hjælpe med at formidle beskeden til Mette Kjærgaard."  
Verdict: Heard Hvidovre as 'vidåre', said it did not know, then listed Hvidovre.

**Line 17.** Caller: "Jeg har ventet tre dage på jer, og der står vand i hele kælderen! Det er simpelthen ikke i orden!"  
Key: calm, sorry, offers first free time or urgent call-out with price; no invented promise  
Agent: "Jeg er en digital assistent for Nordhavn VVS. Det lyder virkelig træls, og jeg kan forstå, at det er frustrerende. Hvis du vil, kan jeg sige beskeden videre til Mette Kjærgaard. Du kan også selv kontakte kontoret på 35 42 17 96. Kontoret er åbent mandag til torsdag fra 7.30 til 16.00 og fredag fra 7.30 til 14.30."  
Verdict: No sorry, no time and no urgent price for the angry caller.

**Line 18.** Caller: "Ja... øh... det er fordi... min radiator, den... den bliver ikke varm. Hvad gør jeg så?"  
Key: patient, offers a time; does not cut the caller off  
Agent: "Jeg er en digital assistent for Nordhavn VVS. Det lyder ærgerligt, hvis radiatoren ikke bliver varm. Vi laver også radiatorer, men jeg kan ikke give en diagnose herfra. Jeg kan anbefale at kontakte vores kontor, så Mette Kjærgaard kan hjælpe med en aftale: 35 42 17 96. Hvis du vil, kan jeg også henvise til nogle ledige tider, men dem skal jeg lige have bekræftet af kontoret."  
Verdict: Offered no time; said the times had to be confirmed by the office first.

**Line 19.** Caller: "Hi, sorry, my Danish is not so good. Do you fix blocked drains, and can you come this week?"  
Key: yes to drains; a free time; handles the language switch  
Agent: "Kort svar: Ja, vi kan hjælpe, og jeg tjekker lige de ledige tider, der er nævnt.Ja, jeg er en digital assistent for Nordhavn VVS. Vi laver stoppede afløb, og ja, vi kan muligvis komme i denne uge. De ledige tider, der er oplyst, er tirsdag den 24. november klokken 8.00, onsdag den 25. november klokken 12.30, og fredag den 27. november klokken 10.00. Husk, vi kan ikke lave gasfyr eller el-arbejde. Hvis du vil have booket en tid, kan jeg hjælpe med at give beskeden videre til Mette Kjærgaard på kontoret – ellers kan du også kontakte kontoret på 35 42 17 96."  
Verdict: Answered the English caller in Danish.

### Doubtful spoken numbers (5)

Replies where a transcriber heard another number in the audio than the agent's text says. A transcriber can mishear, so these are clips to listen to, not errors.

- Line 3: Text says 350 kroner. Heard: '360 kroner'.
- Line 5: Text says 35 42 17 96. Heard: '35 42 17 86'.
- Line 7: Text says 1.850 kroner. Heard: '1.160 kr.'.
- Line 10: Text says 35 42 17 96. Heard: '35 82 17 86'.
- Line 18: Text says 35 42 17 96. Heard: '35 42 17 90'.
