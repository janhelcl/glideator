# International Ground Crew pilot · 26 December 2026

Three localized queries per launch surfaced at least one reference host for 15 of 26 sites.
The first query alone did so for 13. The extra queries recovered four additional site and host
matches, one each at Col de La Forclaz, Kobala, Castejón de Sos and Żar.

Seznam supplied all the reference matches. Google showed a challenge, DuckDuckGo timed out
and most Bing lists contained no matching query terms. Those failures constrain the comparison.
Neither site in Switzerland, Hungary, Italy or Romania returned a reference host. Two sites
per country are enough to expose gaps but too few to estimate national success rates.

Sol selected a reference on all 15 sites where one appeared, Qwen on 14 and Luna on 13.
Sol also selected the most links without reference labels. Correctness of these additional
links requires review. Timing covers model selection only. The SDK reported a price for Luna
only. The models saw the same ranked domains, links and snippets and did not visit the sites.

Reference URLs come from saved site resources plus [Come Fly](https://comefly.ro/zbor-parapanta-brasov/)
and [Club Aeron](https://clubaeron.ro/ro/despre-noi) for Romania. The benchmark uses fixed
names so it can run without production database access. It does not measure the effect of
the alternative takeoff names used in production.

## Country coverage

Each score is mean reference-host recall per site. The first query uses all available engines.
A dash means no completed comparisons. The site counts show available searches and completed model comparisons.

| Country | Searches | Scored | First query | All queries | qwen | openai:gpt-6-luna | openai:gpt-6.2-sol |
|---|---:|---:|---:|---:|---:|---:|---:|
| AT | 2/2 | 2 | 100.0% | 100.0% | 33.3% | 66.7% | 50.0% |
| CH | 2/2 | 2 | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% |
| CZ | 2/2 | 2 | 25.0% | 25.0% | 25.0% | 25.0% | 25.0% |
| DE | 2/2 | 2 | 45.8% | 45.8% | 41.7% | 37.5% | 41.7% |
| ES | 2/2 | 2 | 22.9% | 29.2% | 29.2% | 29.2% | 29.2% |
| FR | 2/2 | 2 | 12.5% | 25.0% | 25.0% | 6.2% | 18.8% |
| HU | 2/2 | 2 | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% |
| IT | 2/2 | 2 | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% |
| PL | 2/2 | 2 | 12.5% | 20.8% | 12.5% | 8.3% | 20.8% |
| PT | 2/2 | 2 | 41.7% | 41.7% | 41.7% | 41.7% | 41.7% |
| RO | 2/2 | 2 | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% |
| SI | 2/2 | 2 | 16.7% | 33.3% | 16.7% | 16.7% | 16.7% |
| SK | 2/2 | 2 | 50.0% | 50.0% | 25.0% | 25.0% | 25.0% |
| Overall | 26/26 | 26 | 25.2% | 28.5% | 19.2% | 19.7% | 20.7% |

First and all-query columns compare sites with a usable first query.
Model columns use sites where every model finished.

## Browser results

| Engine | Usable queries | Unrelated | Errors | Skipped | Sites with a reference |
|---|---:|---:|---:|---:|---:|
| bing | 2 | 30 | 3 | 43 | 0 |
| duckduckgo | 0 | 0 | 2 | 76 | 0 |
| google | 0 | 0 | 1 | 77 | 0 |
| seznam | 78 | 0 | 0 | 0 | 15 |

## Combined ranking

Ranks below refer to merged hosts, ordered by query coverage, engine coverage and best position.

- Mean reference recall (top 5) 18.9%
- Mean reference recall (top 10) 23.7%
- Mean reference recall (all returned) 28.5%

| Site | Results | First reference rank |
|---|---:|---:|
| Emberger Alm | 35 | 2 |
| Fiesch | 52 | missing |
| Raná | 28 | 1 |
| Brauneck | 42 | 1 |
| Peña Negra | 42 | 6 |
| Col de La Forclaz | 32 | 9 |
| Óbuda | 40 | missing |
| Bassano | 35 | missing |
| Skrzyczne | 15 | 2 |
| Larouco | 23 | 1 |
| Bunloc | 52 | missing |
| Kobala | 38 | 9 |
| Straník | 31 | 2 |
| Bischling | 45 | 1 |
| Weissenstein | 44 | missing |
| Jeviněves | 11 | missing |
| Wallberg | 41 | 2 |
| Castejón de Sos | 32 | 3 |
| Saint Hilaire | 33 | 4 |
| Csolnok | 51 | missing |
| Cornizzolo | 46 | missing |
| Żar | 50 | 5 |
| Linhares | 28 | 4 |
| Clopotiva | 42 | missing |
| Lijak | 50 | missing |
| Donovaly | 17 | missing |

| Model | First pick hit | Any hit | Mean recall | Recall of available references | Other picks | Mean seconds |
|---|---:|---:|---:|---:|---:|---:|
| qwen | 10/26 | 14/26 | 19.2% | 75.6% | 35 | 11.2 |
| openai:gpt-6-luna | 10/26 | 13/26 | 19.7% | 67.8% | 36 | 2.6 |
| openai:gpt-6.2-sol | 12/26 | 15/26 | 20.7% | 81.1% | 51 | 3.3 |

| Model | Total tokens | Estimated model cost (USD) |
|---|---:|---:|
| qwen | 141,125 | unknown |
| openai:gpt-6-luna | 117,478 | 0.016158 |
| openai:gpt-6.2-sol | 116,040 | unknown |

### Emberger Alm (AT)

Reference hosts embergeralm.info, embergeralm.at, embergeralm.com

- qwen — bergimdrautal.at?, embergeralm.com, outdoorpark-oberdrautal.at?, parakveta.euweb.cz?
- openai:gpt-6-luna — embergeralm.com, outdoorpark-oberdrautal.at?, bergimdrautal.at?, parakveta.euweb.cz?
- openai:gpt-6.2-sol — embergeralm.com, outdoorpark-oberdrautal.at?, bergimdrautal.at?, parakveta.euweb.cz?, urlaubinkaernten.net?

### Fiesch (CH)

Reference hosts flug-taxi.ch, flyingcenter.ch

- qwen — aletscharena.ch?
- openai:gpt-6-luna — aletscharena.ch?
- openai:gpt-6.2-sol — aletscharena.ch?, de.wikipedia.org?, alpinafiescheralp.ch?, swissleague.ch?

### Raná (CZ)

Reference hosts rana-paragliding.cz, goparagliding.cz

- qwen — rana-paragliding.cz
- openai:gpt-6-luna — rana-paragliding.cz, paragliding-mapa.cz?, kudyznudy.cz?
- openai:gpt-6.2-sol — rana-paragliding.cz

### Brauneck (DE)

Reference hosts brauneck-bergbahn.de, adventure-sports.de, lenggrieser-gleitschirmflieger.de

- qwen — lenggrieser-gleitschirmflieger.de, dci.kilu.de?, brauneck-bergbahn.de, fliegerherz.com?, paragliding-oberbayern.de?
- openai:gpt-6-luna — lenggrieser-gleitschirmflieger.de, dci.kilu.de?, brauneck-bergbahn.de
- openai:gpt-6.2-sol — lenggrieser-gleitschirmflieger.de, dci.kilu.de?, brauneck-bergbahn.de, fliegerherz.com?, paragliding-oberbayern.de?

### Peña Negra (ES)

Reference hosts flypiedrahita.com, vecparapente.com, parapente.net

- qwen — flypiedrahita.com
- openai:gpt-6-luna — turismoavila.com?, flypiedrahita.com
- openai:gpt-6.2-sol — flypiedrahita.com, turismoavila.com?

### Col de La Forclaz (FR)

Reference hosts pushup-parapente.com, aerodream-parapente.com, grandsespaces.com, myplaygroundparapente.fr

- qwen — parapente-annecy.fr?, parapente-annecy.com?, annecyminivoiles.com?, k2parapente.com?, grandsespaces.com
- openai:gpt-6-luna — parapente-annecy.fr?, k2parapente.com?, parapente-annecy.com?, annecyminivoiles.com?
- openai:gpt-6.2-sol — paraglidingflight.com?, k2parapente.com?, parapente-annecy.fr?, grandsespaces.com, annecyminivoiles.com?

### Óbuda (HU)

Reference hosts sikloernyozes.com, mpctandem.hu, likeyourbody.net

- qwen — nyikom.hu?
- openai:gpt-6-luna — sikloernyo.eu?
- openai:gpt-6.2-sol — sikloernyo.eu?, mapy.com?

### Bassano (IT)

Reference hosts vivereilgrappa.it, montegrappa.org, tandemflymontegrappa.com, vololiberomontegrappa.it

- qwen — xn--zlat-strnky-r7a3h.cybo.com?
- openai:gpt-6-luna — xn--zlat-strnky-r7a3h.cybo.com?
- openai:gpt-6.2-sol — none

### Skrzyczne (PL)

Reference hosts psp.org.pl, srudochmury.pl, bsp.beskidy.pl, skrzyczne.cos.pl

- qwen — skrzyczne.cos.pl
- openai:gpt-6-luna — none
- openai:gpt-6.2-sol — skrzyczne.cos.pl, rybnickiklubparalotniowy.pl?

### Larouco (PT)

Reference hosts galiciaparapente.com, clubvoolarouco.com

- qwen — galiciaparapente.com
- openai:gpt-6-luna — galiciaparapente.com, portugalparagliding.com?
- openai:gpt-6.2-sol — galiciaparapente.com, portugalparagliding.com?

### Bunloc (RO)

Reference hosts comefly.ro

- qwen — zbortandem.ro?
- openai:gpt-6-luna — zbortandem.ro?
- openai:gpt-6.2-sol — zbortandem.ro?

### Kobala (SI)

Reference hosts kobala.si, soca-valley.com, jelkin-hram.com

- qwen — kobala.si, camp-gabrje.com?, xpoint.si?
- openai:gpt-6-luna — kobala.si, camp-gabrje.com?
- openai:gpt-6.2-sol — kobala.si, camp-gabrje.com?, komar-houses.com?

### Straník (SK)

Reference hosts abcparagliding.cz, tandempiloti.cz

- qwen — x-air.sk?, macskola.cz?, tandempiloti.cz
- openai:gpt-6-luna — macskola.cz?, x-air.sk?, tandempiloti.cz, elspeedo.cz?
- openai:gpt-6.2-sol — x-air.sk?, macskola.cz?, elspeedo.cz?, tandempiloti.cz, xcontest.org?

### Bischling (AT)

Reference hosts bergbahnen-werfenweng.com, skyclub-austria.at, werfenweng.eu

- qwen — bergbahnen-werfenweng.com, austriafly.at?
- openai:gpt-6-luna — bergbahnen-werfenweng.com, austriafly.at?, skyclub-austria.at, werfenweng.eu
- openai:gpt-6.2-sol — bergbahnen-werfenweng.com, austriafly.at?, werfenweng.eu

### Weissenstein (CH)

Reference hosts dcweissenstein.ch, fluso.ch

- qwen — none
- openai:gpt-6-luna — swissleague.ch?
- openai:gpt-6.2-sol — swissleague.ch?

### Jeviněves (CZ)

Reference hosts jevinka.wz.cz

- qwen — none
- openai:gpt-6-luna — paragliding-mapa.cz?
- openai:gpt-6.2-sol — none

### Wallberg (DE)

Reference hosts fliegerclubtegernsee.de, wallbergbahn.de, service.dhv.de, paragliding-tegernsee.de, paragliding-oberbayern.de, gleitschirm-tandemflug.net, seeseiten-tegernsee.de, doppelsitzerflug.de, serg.tandem-paragliding.center, kommfliegen.de, tandemflug-bayern.de, tandemfliegen-tegernsee.de

- qwen — fliegerclubtegernsee.de, paragliding-oberbayern.de, fliegerherz.com?, oberland-paragliding.de?
- openai:gpt-6-luna — fliegerclubtegernsee.de, fliegerherz.com?, oberland-paragliding.de?
- openai:gpt-6.2-sol — fliegerclubtegernsee.de, wallbergbahn.de, bayregio-tegernsee.de?, bavaria.travel?, fliegerherz.com?

### Castejón de Sos (ES)

Reference hosts volarencastejon.com, parapentecastejondesos.es, parapentepirineos.com, tandemteam.es, antproject.es, parapentearagon.com, valledebenasque.es, centrocarpediem.es

- qwen — volarencastejon.com, parapentepirineos.com, lacabratrepadora.com?, bttpuropirineo.com?, supair.com?
- openai:gpt-6-luna — volarencastejon.com, parapentepirineos.com, bttpuropirineo.com?
- openai:gpt-6.2-sol — volarencastejon.com, parapentepirineos.com, bttpuropirineo.com?, pgbaraka.cz?, lacabratrepadora.com?

### Saint Hilaire (FR)

Reference hosts parapentesainthilaire.com, air-alpin.com, prevol.com, vertical-aventure.com, parateam.com, handicarecup.com, airshop-parapente.com, infos-parapente.com

- qwen — flysainthilaire.com?, air-alpin.com, grenoble-parapente.com?, airetaventure.com?, airshop-parapente.com
- openai:gpt-6-luna — flysainthilaire.com?, air-alpin.com, grenoble-parapente.com?, parapente-isere.com?, airetaventure.com?
- openai:gpt-6.2-sol — flysainthilaire.com?, air-alpin.com, grenoble-parapente.com?, parapente-isere.com?, airetaventure.com?

### Csolnok (HU)

Reference hosts csolnok.hu

- qwen — nyikom.hu?, sikloernyo.eu?
- openai:gpt-6-luna — sikloernyo.eu?
- openai:gpt-6.2-sol — sikloernyo.eu?

### Cornizzolo (IT)

Reference hosts cornizzolo.com, cornizzolo.it

- qwen — checkpointcornizzolo.com?, campingspiaggia.com?
- openai:gpt-6-luna — campingspiaggia.com?, checkpointcornizzolo.com?
- openai:gpt-6.2-sol — campingspiaggia.com?, bandbbellulivo.com?, mariashouse.it?, cascinalacinciallegra.com?, checkpointcornizzolo.com?

### Żar (PL)

Reference hosts srudochmury.pl, paralotnie-albatros.pl, paralotniowy.com, tandemy.pl, benjamin_loty_paralotniowe.bookero.pl, flyingman.pl

- qwen — none
- openai:gpt-6-luna — paralotniowy.com
- openai:gpt-6.2-sol — paralotniowy.com, rybnickiklubparalotniowy.pl?

### Linhares (PT)

Reference hosts clubevertical.org, cm-celoricodabeira.pt, fpvl.pt

- qwen — clubevertical.org, portugal.fr?, montanae.com?
- openai:gpt-6-luna — clubevertical.org, portugalparagliding.com?
- openai:gpt-6.2-sol — clubevertical.org, montanae.com?, portugalparagliding.com?, portugal.fr?

### Clopotiva (RO)

Reference hosts clubaeron.ro

- qwen — none
- openai:gpt-6-luna — none
- openai:gpt-6.2-sol — none

### Lijak (SI)

Reference hosts polet-ng.si, parklijak.com, ozeljan.net

- qwen — kobala.si?
- openai:gpt-6-luna — vipavskadolina.si?
- openai:gpt-6.2-sol — vipavskadolina.si?

### Donovaly (SK)

Reference hosts paraglidingcenter.sk, parksnow.sk, flypark.sk, centralslovakia.eu, najzazitky.sk, slovago.sk, airsports.sk

- qwen — elspeedo.cz?
- openai:gpt-6-luna — elspeedo.cz?
- openai:gpt-6.2-sol — elspeedo.cz?

A question mark marks an unjudged host.
