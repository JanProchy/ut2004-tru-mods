# LG unregy: analýza kódu a měření (21. 10. 2026)

## 1. Co TUS skutečně provozuje (UT2004 query typ 1 = rules, 21. 10. 2026 ~23:45 CEST)

**TUS hlavní, 185.107.97.16:7777 ("The Usual Suspects TAM v4.5")**
- ServerVersion = 3369 (ne 3374, i když 333networks dříve hlásilo 3374)
- TAM: `ReTAM_Mutator`, "Re - Version = 4.5" – vlastní/privátní TAM, ne 3SPN/WS3SPN
- Žádný klíč "Enhanced Netcode", žádný UTComp → nejspíš **bez ping kompenzace (NewNet)**
- GameSpeed = 1.04 (hra o 4 % rychlejší → vyšší rychlosti pohybu)
- Mutátory: TRUltimateAdmin, MutVendetta, MutAIAimCorrection, Zound v5.5, MutDMOverride, MutNecro, splitadre, MutGameSpeed, MutEmoticons, MutSoLToolz v12, MutClanManager, Misc_StatsAdminMutator, HorstieZound100(xl), MutRealtimeEditRecords, MutTunnelcast
- Pravidla: StartingHealth 100, StartingArmor 100, RoundTimeLimit 2, RoundScoreLimit 11, bRandomPickups, overtime health drain 5/3 s, FF 50 % reverse, všechny adrenalinové komba vypnuté
- AdminEmail = https://discord.gg/6BWEmmqQfS

**TUS pickup, 185.107.97.18:7777 ("Hitscan]x[TuS TAM PICKUP")**
- 3369, `TAM_Mutator` + **UTComp/3SPN "Wicked Sick V26"** (= zenakuten WSUTComp/WS3SPN), **Enhanced Netcode = True**, Max Tick Rate 90, Current 83.58

**{New} International, 185.107.96.227:7777**
- 3374, 3SPN 3.195 AT (Freon), TickRate 60/60, MutUTAN, GameSpeed 1.10, bez UTComp/NewNet

## 2. Odhad tickrate z fáze odpovědí na query

Server odpovídá na UDP query jen na hranici ticku → časy příchodu odpovědí jsou fázově zarovnané s periodou ticku. Pro kandidátní frekvence se počítá Rayleighova koncentrace fáze R (0 = náhodné, 1 = dokonale pravidelné). Ověřeno na serverech, které tickrate hlásí.

| Server | Hlášeno | Změřeno | R v 10s oknech |
|---|---|---|---|
| {New} | 60/60 | 60.00 Hz | 0.70–0.92 |
| TUS pickup | 83.58 (max 90) | 83.60 Hz | 0.80–0.85 |
| TUS hlavní (8/16 hráčů) | nehlásí | 71.3–71.7 Hz | 0.39–0.61 |
| TUS Leaseweb (0/16) | nehlásí | ~67 Hz | slabé |

Všechny tři NFO servery jsou na stejné síti a trase (185.107.96–97.x), takže rozdíl v R není síťový. Interpretace: hlavní TUS má při zátěži nepravidelnější délku ticku (frame-time jitter, CPU hitche), což je pro hitscan i pohyb horší. Jde o nepřímý ukazatel, ne o důkaz.

## 3. Jak funguje ping kompenzace WSUTComp (NewNet) pro LG – z kódu

Zdroj: github.com/zenakuten/WSUTComp, Classes/NewNet_SniperRifle.uc, NewNet_SniperFire.uc, PawnCollisionCopy.uc, MutUTComp.uc, TimeStamp*.uc

1. Server každý tick zvýší čítač, uloží čas do `StampArray[counter%256]` a zakóduje čítač do rotace neviditelného `TimeStamp_Pawn` (bAlwaysRelevant, NetPriority 50).
2. Klient při výstřelu pošle `NewNet_ServerStartFire(mode, stamp, dt, rotace, pozice oka, bBelievesHit, zasažený aktér)`. `dt` = čas od příchodu posledního razítka.
3. Server spočte `PingDT = now − StampArray[stamp] − dt + 0.5·AverDT` a „přetočí“ kopie hráčů (`PawnCollisionCopy`) do minulosti lineární interpolací v historii pozic (historie max. 0.35 s, záznam každý server tick).
4. Výstřel se trasuje z klientem poslané pozice a směru, **jen pokud** `IsReasonable`: vzdálenost klientské pozice oka od serverové < √1250 ≈ 35 UU. Jinak server použije **svou vlastní** pozici i rotaci.
5. Pokud klient tvrdí zásah a server ho nenajde, server zkouší časové posuny ±0.01 s až do ±(0.04 + 2·AverDT) s (při 35 Hz ≈ ±97 ms, při 90 Hz ≈ ±62 ms). Obráceně umí i „odebrat“ zásah, který klient neviděl.
6. **Headshot** se vyhodnocuje `Pawn(Other).IsHeadShot(PawnHitLocation, ...)` na **skutečném** (nepřetočeném) hráči – zásahový bod je jen posunut o rozdíl pozic. Kopie nese jen pozici, rotaci a crouch; ne fyziku/animaci. V kódu je TODO „handle crouching differences“.

HexedNET (hexengraf) používá stejný princip, ale vlastní RTT odhad a přísnější kontrolu pozice: `(Diff dot Diff) < 360` (≈ 19 UU) **a** úhel pohledu `dot > −0.5`. Má volitelnou „client-side collision“ s rekonsiliací (`ReconTrace`) po krocích kolem odhadnutého času.

## 4. Mechanismy vzniku unregů (z kódu + UE2 netcode)

- **Bez ping kompenzace (stock 3369/3374, ReTAM?)**: server trasuje v okamžiku, kdy RPC dorazí, proti aktuálním pozicím. Hráč vidí cíl o ~ping/2 (stav ze serveru) + extrapolaci starý; výstřel dorazí o další ~ping/2 později. Při rychlosti 440 UU/s (chůze) až ~660 UU/s (dodge), ×1.04 GameSpeed na TUS, a ping 30–60 ms je posun 15–40 UU, srovnatelný s poloměrem válce 25 UU. Kdo nemíří „s předstihem o ping“, minul.
- **Extrapolace na klientu**: UE2 nemá interpolační buffer, simulované proxy se extrapolují rychlostí. Při změně směru (dodge, skok, dopad) klient vidí pozici, která na serveru nikdy neexistovala → i s NewNet může být „zásah“ mimo historii; řeší to jen hledání ±40–100 ms.
- **Kontrola věrohodnosti pozice (IsReasonable)**: při dodgi, výtahu, korekci pozice nebo ztrátě paketu se klientská a serverová pozice střelce rozejdou o víc než 35 UU → server střílí ze své pozice a se svou rotací → unreg u jinak přesné rány.
- **Headshoty**: hlava se počítá z aktuální (ne přetočené) animace na serveru; na dedikovaném serveru se animace odhaduje (stock xPawn.IsHeadShot přehrává idle/air pózu). LG headshot = 2× damage → „unreg headshotu“ je pro TAM s 100/100 HP velmi citelný.
- **Nízký nebo nepravidelný tickrate**: hrubší historie, hrubší razítka, delší čekání na zpracování RPC, horší extrapolace. Nepravidelné ticky (jitter) zhoršují všechny výše uvedené.
- **Netspeed / šířka pásma**: při saturaci (netspeed 10000, 10+ hráčů, efekty) server neposílá aktualizace všech pawnů každý tick → klient vidí cíl starší, než odpovídá razítku → NewNet přetočí na špatný čas.
