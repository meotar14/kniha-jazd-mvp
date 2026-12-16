# Používateľská príručka

Návod na prácu s aplikáciou. Prehľad všetkých funkcií je v dokumente [Funkcionality](FUNKCIONALITY.md).

## 1. Ako je aplikácia rozložená

Hore sú štyri záložky: `Mesiac`, `Jazdy`, `Evidencia` a `Nastavenia`. Vpravo hore vyberieš vozidlo, mesiac a rok. Tým je určený mesačný plán, s ktorým pracuješ. Tlačidlo ◐ prepína svetlý a tmavý vzhľad. Rok vo výbere hore môže byť od 2000 do 2100, šípky sa tam zastavia. Ak napíšeš rok mimo tohto rozsahu, aplikácia ho odmietne: `Rok musí byť 2000 až 2100.` Vedľa neho je tvoje meno s ponukou `Môj účet` a `Odhlásiť`.

- `Mesiac` je hlavná obrazovka. Vľavo je súhrn plánu. Vpravo je zoznam jázd a tankovaní v poradí podľa dátumu.
- `Jazdy` je úplná tabuľka jázd a tankovaní. Má filtre, nastavenie stĺpcov, výber riadkov a hromadné mazanie.
- `Evidencia` obsahuje `Autá`, `Vodiči` a `Zákazníci`.
- `Nastavenia` obsahujú údaje o spoločnosti, logo, import zákazníkov, dni pracovného voľna, `Môj účet`, `Používatelia` (len správca) a zálohu (len správca).

V ľavom hornom rohu je logo. Slabo ho vidno aj na pozadí, ako šikmo opakovaná vodotlač. Ak nenahráš vlastné logo, zobrazí sa predvolené. Postup je v časti 10.

Stránka používa pre to isté slová `auto` aj `vozidlo`. V `Evidencii` je `Auto`, vo výbere hore a v hláseniach `vozidlo`. Príručka používa slovo, ktoré je na danom mieste na obrazovke.

### Prihlásenie a odhlásenie

Pri otvorení aplikácie uvidíš prihlasovaciu obrazovku. Napíš `Meno` a `Heslo` a stlač `Prihlásiť sa`. Oko pri hesle ho ukáže, aby si videl, čo píšeš. Meno a heslo ti dá správca aplikácie.

- Ak je meno alebo heslo zlé, uvidíš `Meno alebo heslo nie je správne.` Aplikácia nepovie, čo z toho je zlé. Skús to znova.
- Po viacerých zlých pokusoch za sebou sa prihlásenie na chvíľu zamkne. Obrazovka ukáže odpočítavanie (napríklad `Prihlásenie je dočasne zamknuté, skús o 40 s.`). Je to len informácia: tlačidlo `Prihlásiť sa` ostáva použiteľné a aplikácia ti hneď odpovie, či je meno ešte zamknuté. Počkaj, kým odpočítavanie skončí, alebo požiadaj správcu, aby ti zámok zrušil. Záložný účet správcu sa podľa mena nezamyká.
- Ak uvidíš `Server je zaneprázdnený, skús to za chvíľu.`, skús to o chvíľu znova.
- Ak sa prihlásenie nepodarí inak (napríklad `Server neodpovedá`), skús to znova a ak to nepomôže, povedz to správcovi.

Po dlhšej nečinnosti ťa aplikácia odhlási. Obrazovka sa vtedy otvorí znova s textom `Platnosť prihlásenia vypršala.` Prihlás sa a pokračuj. To, čo si mal rozpísané, ostane. Ak ti prihlásenie vypršalo práve vtedy, keď si niečo ukladal, po novom prihlásení uvidíš `Prihlásil si sa. Možno sa posledná akcia neuložila, skontroluj a zopakuj.` Skontroluj, či sa akcia uložila, a ak nie, zopakuj ju.

V ponuke s tvojím menom vpravo hore sa dlhé meno skráti, celé meno ukáže popis pri nastavení myši. Odhlásiš sa tlačidlom `Odhlásiť` v tejto ponuke. Ak sa odhlásenie nepodarí, uvidíš `Odhlásenie sa nepodarilo, skús to znova.` a ostaneš prihlásený. Ak je server práve bez databázy, stránka ťa odhlási, ale cookie, ktorú by si niekto skopíroval, platí na serveri až do vypršania prihlásenia. Na zdieľanom počítači preto zavri aj prehliadač.

Ak ti správca nastavil nové alebo dočasné heslo, po prihlásení uvidíš obrazovku `Zmena hesla`. Napíš súčasné (dočasné) heslo, dvakrát nové heslo (aspoň 15 znakov, iné ako súčasné) a stlač `Zmeniť heslo`. Dovtedy sa do aplikácie nedostaneš. Ak si heslo nechceš meniť hneď, tlačidlom `Odhlásiť sa` na tej istej obrazovke sa odhlásiš.

### Môj účet

V ponuke s tvojím menom vyber `Môj účet`. Otvorí sa karta v `Nastaveniach`. Tam si zmeníš heslo: napíš `Súčasné heslo`, dvakrát `Nové heslo` (aspoň 15 znakov) a stlač `Zmeniť heslo`. Ostatné prihlásenia tvojho účtu sa tým skončia, ty ostaneš prihlásený. Zlé súčasné heslo aplikácia odmietne. Aj tu platí krátke čakanie po viacerých zlých pokusoch. Ak ťa aplikácia počas zmeny odhlási, polia sa vyčistia a prihlásiš sa znova.

### Roly: správca a používateľ

- **Správca** môže všetko. Zakladá používateľov, mení nastavenia a logo, robí zálohu a obnovu, pridáva, upravuje a maže autá a vodičov a pridáva a maže dni voľna.
- **Používateľ** vedie knihu jázd: jazdy, plány, tankovania, zákazníkov, generovanie, exporty a import zákazníkov. Nevidí kartu `Používatelia`, zálohu, údaje spoločnosti ani tlačidlá na zakladanie, úpravu a mazanie áut a vodičov a na pridávanie a mazanie dní voľna. Ak sa o to pokúsi iným spôsobom, aplikácia ho odmietne: `Na túto akciu treba oprávnenie správcu.`

Okrem toho existuje jeden záložný účet, ktorý spravuje ten, kto aplikáciu prevádzkuje. Je vždy správca. Ukáže sa v zozname používateľov, ale nedá sa tu meniť ani zmazať.

### Používatelia (správca)

V `Nastaveniach` je karta `Používatelia`. Správca v nej vidí všetkých, ich rolu, stav (aktívny, vypnutý, dočasne zamknutý, musí zmeniť heslo) a posledné prihlásenie (v tvojom miestnom čase).

- `Pridať používateľa`: napíš `Prihlasovacie meno` (3 až 32 znakov: písmená bez diakritiky, číslice, bodka, podčiarkovník, pomlčka), voliteľne `Zobrazované meno` a vyber `Rolu`. Heslo aplikácia vygeneruje. Môžeš ho nahradiť vlastným (aspoň 15 znakov) alebo stlačiť `Vygenerovať nové heslo`. Po `Vytvoriť` sa heslo ukáže len raz. Odovzdaj ho používateľovi. Pri prvom prihlásení si zvolí vlastné.
- `Nové heslo`: nastaví používateľovi nové dočasné heslo (ukáže sa len raz) a odhlási ho všade. Pri vlastnom účte je tlačidlo vypnuté, svoje heslo meň v `Môj účet`.
- `Vypnúť` a `Zapnúť`: vypnutý používateľ sa neprihlási a hneď ho to odhlási.
- `Urobiť správcom` a `Urobiť používateľom`: zmení rolu. Platí hneď.
- `Odomknúť`: zruší čakanie po zlých pokusoch. Tlačidlo je len pri zamknutom mene.
- `Zmazať`: zmaže účet po potvrdení.

Seba nemôžeš vypnúť, zmazať ani zmeniť na používateľa. Ak sa okno zavrie, kým sa účet ešte zakladá, heslo sa nezobrazí. Aplikácia to napíše. Vtedy použi `Nové heslo`.

### Mesačný sprievodca

Mesiac sa robí na záložke `Mesiac` v štyroch krokoch. Sú nad súhrnom a každý je dostupný kedykoľvek, poradie nie je povinné.

1. `Plán`: údaje plánu (vozidlo, vodič, adresa základne, stavy tachometra).
2. `Jazdy a tankovania`: zápis jázd a tankovaní, generovanie chýbajúcich jázd.
3. `Kontrola`: report s kilometrami a spotrebou.
4. `Export`: stiahnutie súborov.

Ak pre vybrané vozidlo a mesiac ešte nie je plán, aplikácia to napíše a ponúkne tlačidlo `Vytvoriť plán`.

## 2. Prvé nastavenie

V `Nastaveniach` vyplň názov spoločnosti, IČO, adresu sídla alebo základne a podľa potreby logo. Názov spoločnosti sa používa v hlavičke aplikácie a v hlavičke mesačných hárkov exportov `Jazdy plánu (Excel)` a `Plán s tankovaniami (Excel)`. Logo sa zobrazuje len v aplikácii (v rohu a ako slabá vodotlač na pozadí).

## 3. Základné údaje

Pred generovaním jázd treba mať auto, vodiča a zákazníkov. Všetko je v `Evidencii`.

**Auto.** Zadaj `ŠPZ`, `Model`, `Spotreba (l/100 km)` (spotreba, ktorú od auta očakávaš) a `Objem nádrže (l)`. Voliteľne vyber hlavného vodiča. Ten sa potom predvyplní pri novom pláne. Auto môže mať vlastný zoznam zákazníkov, oddelený od spoločného.

**Vodič.** Zadaj meno a číslo vodičského preukazu.

**Zákazník.** Zadaj názov, adresu a vzdialenosť od základne v km. Vzdialenosť môžeš dať vypočítať tlačidlom `Dopočítať km z mapy` (pozri časť 6). Zákazníka, ktorého nechceš v generovaných jazdách, vyraď z generovania.

Zákazníkov môžeš triediť podľa mena, vzdialenosti, vytvorenia alebo úpravy. Označených zákazníkov môžeš naraz zaradiť do generovania alebo z neho vyradiť. Pri tlačidlách hromadných akcií vidíš `Vybrané: N`, teda koľko riadkov máš označených.

Auto nezmažeš, kým má mesačný plán alebo kým sa zákazníci z jeho vlastného číselníka používajú v jazdách. Vodiča nezmažeš, kým je v mesačnom pláne alebo je hlavným vodičom auta. Zákazníka nezmažeš, kým sa používa v jazdách. Aplikácia povie prečo.

## 4. Mesačný plán

Plán patrí jednému vozidlu a jednému mesiacu. Pre vozidlo a mesiac môže byť len jeden. Zadávaš:

- vozidlo a vodiča,
- rok a mesiac,
- adresu základne,
- počiatočný stav tachometra,
- koncový stav tachometra, ak ho už poznáš.

Ak existuje plán predchádzajúceho mesiaca, počiatočný stav sa doplní z jeho koncového stavu. Inak ho musíš zadať.

Koncový stav môžeš nechať prázdny, kým mesiac beží. Plán sa uloží s koncovým stavom rovnakým ako počiatočný a súhrn upozorní, že koncový stav chýba. Keď poznáš koncový stav, plán uprav.

Voliteľne zapni `Zohľadniť 10 % súkromných km mimo evidencie jázd`. Samotné uloženie plánu súkromné jazdy nevytvorí. Vzniknú až pri generovaní (časť 7): 10 % mesačného nájazdu sa vtedy vytvorí ako súkromné jazdy, ak je pri tlačidle `Generovať jazdy (uprednostniť pracovné dni)` zapnuté políčko `Pri generovaní započítať 10 % súkromných km mimo evidencie jázd`. Vidno ich v zozname jázd. V exportoch majú účel `Súkromná jazda` a bez adries. Počítajú sa do celkového nájazdu.

Zmazanie plánu zmaže aj jeho jazdy a tankovania. Aplikácia sa pred tým spýta a upozorní, že sa zmažú aj jazdy a tankovania plánu. Po zmazaní jedného plánu aplikácia napíše `Plán bol zmazaný (aj s jazdami a tankovaniami).`, po zmazaní viacerých napríklad `Zmazané: 2 plány (aj s jazdami a tankovaniami).`

## 5. Tankovania

Tlačidlom `Tankovanie` zapíšeš tankovanie. Povinné sú `Vozidlo`, `Dátum` a `Litre`. Voliteľne vyplň `Cena tankovania (€)`, `Mesto tankovania` a `Tachometer` a zaškrtni `Tankovanie v zahraničí`. Plán sa nájde sám podľa vozidla a dátumu. Ak plán pre ten mesiac nie je, aplikácia ťa upozorní.

Tankovanie nemôže mať viac litrov, než je objem nádrže auta.

### Čítanie bločku (ak je zapnuté)

Ak správca zapol čítanie bločkov, okno `Tankovanie` má hore tlačidlo `Odfotiť alebo nahrať bloček`. Ak ho nevidíš, čítanie nie je zapnuté a tankovanie zapisuješ ručne ako doteraz. Pod tlačidlom je veta o tom, kam sa bloček pošle (na prečítanie do služby Mistral AI; v aplikácii sa neukladá) a upozornenie, že môže obsahovať číslo karty alebo meno. Bloček s citlivými údajmi radšej nenahrávaj.

Postup:
1. Najprv vyber `Vozidlo` (podľa neho sa hľadá možný duplikát).
2. Stlač `Odfotiť alebo nahrať bloček` a vyber fotku alebo PDF (JPEG, PNG, WebP, PDF). Na telefóne ti výber súboru podľa prehliadača ponúkne aj fotoaparát. Veľkú fotku (nad 8 MB) stránka sama zmenší; PDF sa nezmenšuje. Na jednom nahratí môže byť viac bločkov (viac na jednej strane alebo viac strán v PDF; najviac 8 strán a 40 bločkov). Kým sa číta, vidíš `Čítam bloček…` s počtom sekúnd a tlačidlo `Zrušiť`.
3. Ak je na nahratí jediný bloček, formulár sa predvyplní hneď. Ak je ich viac, uvidíš zoznam: strana, dátum, litre, spolu a stav (`nové`, `označené na kontrolu`, `možný duplikát`, `uložené`, `preskočené`). Pri každom je `Skontrolovať`. Pod zoznamom je `Ďalší` (ďalší neuložený bloček). Kým je otvorený len zoznam, tlačidlo uloženia sa neukazuje a nad zoznamom je veta `Najprv vyber bloček zo zoznamu.`; formulár je vtedy stlmený a nedá sa doň písať. Ukladá sa vždy jeden bloček, ktorý máš otvorený.
4. Pri otvorenom bločku vidíš vľavo `Z bločku`: hodnoty tak, ako sú vytlačené (dátum, litre, cena za liter, spolu, mesto, mena, palivo, krajina) a pod nimi zmenšenú fotku bločku, ktorú môžeš kliknutím zväčšiť. Vpravo je formulár predvyplnený. Porovnaj ho s bločkom, oprav, čo treba, a ulož bežným tlačidlom. Nič sa neuloží bez teba. Odometer (`Tachometer`) sa nikdy nepredvypĺňa, zadávaš ho ty.
5. Po uložení sa vrátiš na zoznam a stav bločku je `uložené`. Bloček, ktorý nechceš, dáš `Preskočiť`; `Späť na zoznam` ho nechá neuložený. Pri návrate na zoznam, pri preskočení aj po uložení sa formulár vyprázdni, aby sa hodnoty jedného bločku nedostali k inému.

Značky pri poliach:
- `z bločku` (malá, pokojná značka v tlmených farbách, bez oranžovej): hodnota je z bločku a čítanie ju nepovažuje za sporú. Aj tak ju porovnaj. Veta `Porovnaj hodnoty s bločkom.` je v tom prípade tiež pokojná; oranžová je len vtedy, keď je niečo označené `skontroluj` alebo `chýba`.
- `z bločku – skontroluj: …` (oranžová, výrazný rámik): čítanie si nie je isté; za dvojbodkou je dôvod. Takéto hodnoty VŽDY skontroluj podľa bločku.
- `chýba` (prerušovaný rámik): hodnota sa na bločku nenašla alebo sa vynechala; pole je prázdne, vyplň ho sám.
Značka zmizne, keď pole začneš upravovať (alebo vyberieš deň v kalendári); odmietnuté uloženie ostatné značky nechá. Pod `Z bločku` môžu byť aj upozornenia a stránka môže ukázať, že pre mesiac dátumu nemáš plán (`Pre tento mesiac nemáš plán, tankovanie sa možno neuloží.`).

Čo znamenajú upozornenia a čo robiť:
- Dátum sa nedá prečítať, je starý alebo v budúcnosti, alebo je na bločku viac rôznych dátumov (aj dátum tlače či splatnosti): dátum je prázdny alebo označený, vyber správny podľa bločku. Dátumy sa čítajú v poradí deň, mesiac, rok.
- `Litre × cena za liter sa nerovnajú sume`, `Čísla na bločku sa dajú prečítať viacerými spôsobmi`, `Počet litrov vyzerá nepravdepodobne`: porovnaj čísla a oprav. Nikdy sa nepočíta za teba.
- `Na bločku nie je vidieť jednotku litre`: množstvo ostane vyplnené, ale over, že sú to litre.
- Bloček za elektrinu (kWh), v kilogramoch alebo s inou jednotkou: litre sa nevyplnia.
- Suma sa vypĺňa len v eurách. Bloček v inej mene (napríklad CZK) sa nevyplní a stránka to napíše; ak je na strane viac mien, je to označené; ak sa mena nedá rozpoznať, suma sa tiež nevyplní.
- Storno, vrátenie alebo záporná suma: hodnoty sa nevyplnia, dátum aj mesto sú prázdne a bloček je označený. Vrátenie nezapisuj ako tankovanie.
- Bloček zo zahraničia: ak je vytlačená iná krajina než Slovensko, políčko `Tankovanie v zahraničí` sa zaškrtne a je označené. Ak je na strane viac bločkov z rôznych krajín, krajina sa nenastaví a musíš ju určiť sám.
- `Tankovanie s týmto dátumom a litrami už existuje.`: pre to isté vozidlo už je zapísané tankovanie s rovnakým dátumom a litrami (v rámci 0,01 l). Je to len upozornenie, ukladanie nič nebráni.
- Strana sa nepodarila prečítať: stránka napíše `Strana N sa nepodarilo prečítať, skús ju nahrať znova.`; ostatné strany sú v zozname.
- Ak sa nenašlo žiadne tankovanie, uvidíš `Nenašiel som žiadne tankovanie.`

Nahradenie čítania a zatvorenie okna:
- Ak vyberieš nový súbor, kým máš neuložené bločky, stránka sa spýta, či ich `Nahradiť`, alebo `Ponechať`.
- Ak zatváraš okno s neuloženými bločkami (tlačidlo `Zavrieť` alebo Esc), stránka sa spýta, či sa vrátiš (`Späť`), alebo zatvoríš (`Zavrieť aj tak`); stratia sa aj hodnoty vo formulári. Esc alebo `Zavrieť` pri otvorenej otázke len otázku zruší. Zatvorením okna sa nič z bločku nikde neuloží.

Na čo sa nespoliehať:
- Čítanie nie je dokonalé. Vždy skontroluj oranžové hodnoty a najlepšie aj ostatné.
- Ten istý súbor prečítaný dvakrát môže dať iné hodnoty.
- Slovo `Dátum tlače` samo na riadku nad dátumom sa rozpozná len vtedy, keď je riadok nad dátumom len tento popis.
- Každý bloček na strane s viacerými krajinami je označený oranžovo pri krajine; tak je to určené.
- Popis tlače alebo splatnosti s ďalšími slovami samotný na riadku nad dátumom (`Printed on`, `Due on`, `Dátum a čas tlače`, `Fälligkeitsdatum`, `Splatné do`; to isté platí pre `Datum tisku`, `Vytištěno` a `Faelligkeit`) sa nerozpozná: takýto dátum môže vyzerať v poriadku; porovnaj ho vždy s bločkom.
- Názov predajne alebo stanice, ktorý je slovom popisu (`Print`, `Tlač`, `Due`), tesne pred dátumom na tom istom riadku označí dátum oranžovo.
- Hlavička v dvoch stĺpcoch (napríklad `Dátum | Splatnosť`) nad dvoma dátumami označí oranžovo oba dátumy.
- `Zmena <suma> <dátum>` na jednom riadku označí dátum oranžovo.
- Nesprávny dátum zo susedného bločku na strane s viacerými bločkami sa nezistí; pri takých stranách skontroluj dátum každého bločku.
- Vrátenie vytlačené len s kladnými sumami a bez slova o vrátení sa nerozpozná. Pomlčka s medzerami po obyčajnom slove (`Suma - 69,39`) sa číta ako oddeľovač, nie ako mínus.
- Zápis jednotky ako `ℓ` alebo iný nezvyčajný zápis dá označené litre (hodnota ostane). Veľké `SI` v texte (napríklad `NECHAJTE SI`) môže dať označenú krajinu.
- Správanie fotiek zo Safari a iPhonu (formát HEIC, otočenie) správcovia neoverili; ak sa fotka neprečíta, skús inú alebo PDF.
- Chybové texty (napríklad `Súbor je príliš veľký (najviac N MB).`, `Čítanie je práve zaneprázdnené`) píše server po slovensky; pri zaneprázdnení stránka odpočítava a nič nezopakuje sama.

### Dátum s kalendárom

Všetky polia s dátumom (jazdy, tankovania, dni voľna, úpravy) majú textové pole a vedľa neho tlačidlo kalendára; prehliadačový výber sa nepoužíva.
- Môžeš dátum napísať: `3.12.2026`, `03.12.26`, `3/12/2026` alebo `2026-12-03` (najprv deň). Zápis bez oddeľovačov sa číta ako osem alebo šesť číslic (`03122026`, `031226`); sedemmiestny zápis sa číta len vtedy, keď sa dá rozumieť jediným spôsobom, inak píš s bodkami. Čo sa nedá prečítať, pole označí hláškou `Zadaj dátum ako 3.12.2026`.
- Kalendár otvoríš tlačidlom pri poli alebo šípkou dole v poli. Týždeň začína pondelkom, názvy sú po slovensky, dnešný deň má bodku. Vybrať sa dá aj minulý deň.
- Klávesnica: šípky pohybujú výberom, `Enter` alebo medzerník vyberie deň, `PageUp`/`PageDown` mení mesiac (s `Shift` rok), `Home`/`End` skočí na pondelok a nedeľu týždňa, `Esc` zatvorí len kalendár (okno pod ním ostáva). `Tab` z posledného dňa kalendár zatvorí.
- Pri predvyplnení z bločku je v poli hneď vidieť dátum z bločku; ak ho čítanie nenašlo, pole je prázdne.

## 6. Jazdy

### Ručná jazda

Ručná jazda je jazda, ktorú chceš mať v evidencii presne tak, ako ju zadáš. Hodí sa aj na služobné cesty na viac dní: vyplň `Dátum` a `Dátum do`. Oba dni musia byť v mesiaci plánu. V dňoch ručných jázd generátor nevytvára ďalšie služobné jazdy. Ak je pri generovaní zapnuté `Pri generovaní započítať 10 % súkromných km mimo evidencie jázd`, môže v ten istý deň pridať súkromnú jazdu (pri viacdňovej ručnej jazde v deň `Dátum`).

### Rýchle zadanie služobnej cesty

- Po výbere plánu sa `Štartová adresa` vyplní adresou základne. Ak ju prepíšeš, aplikácia ju už nemení.
- Po výbere zákazníka sa vyplní `Cieľová adresa` a vzdialenosť z jeho záznamu. Pri políčku vidíš, odkiaľ číslo je: `z číselníka zákazníkov`, `odhad vzdialenosti` alebo `zadané ručne`.
- Políčko `Cesta tam a späť` je predvolene zapnuté a vzdialenosť zdvojnásobí. V poli je vždy číslo, ktoré sa uloží.
- Číslo, ktoré do poľa napíšeš ručne, aplikácia neprepíše ani pri výbere zákazníka, ani pri prepnutí `Cesta tam a späť`. Výnimkou je tlačidlo `Odhadnúť vzdialenosť`: to číslo v poli nahradí odhadom.
- Ak už pre rovnaký deň a zákazníka jazda existuje, aplikácia upozorní. Jazdu môžeš aj tak uložiť.
- Po uložení sa formulár vyčistí. Plán a dátum ostanú. Počas ukladania je tlačidlo zamknuté a ukazuje `Ukladám…`, aby sa jazda neuložila dvakrát.

### Odhad vzdialenosti

Tlačidlá `Odhadnúť vzdialenosť` (pri jazde) a `Dopočítať km z mapy` (pri zákazníkovi) vypočítajú vzdialenosť cez verejné mapové služby. Na to sa na internet pošle štartová a cieľová adresa. Pri jazde je to `Štartová adresa` (predvyplnená adresou základne z plánu), pri zákazníkovi `Adresa sídla / základne` z `Nastavení`, ktorú treba mať vyplnenú. Výsledok je orientačný, skontroluj ho. Ak služba neodpovie alebo adresu nenájde, zobrazí sa krátka správa a vzdialenosť zadáš ručne.

### Odhad paliva

V zozname jázd je stĺpec `Odhad paliva`. Ukazuje sa len pri ručných služobných jazdách, nie pri súkromných ani generovaných. Je to len odhad, nie je to faktúra, náhrada ani daňový doklad. Nikde sa neukladá, nie je v exportoch ani v zálohe.

Odhad je vzdialenosť × spotreba auta × cena za liter z posledného tankovania toho auta v deň jazdy alebo pred ním. Zahraničné tankovania a tankovania bez ceny sa preskočia. Ak sa použiteľná cena nenájde, stĺpec ukáže `bez ceny`. Stĺpec ukáže `bez ceny` aj vtedy, ak má posledné tankovanie nezmyselnú cenu za liter. Starší záznam sa vtedy nepoužije. Nad zoznamom je počet jázd bez ceny. Stĺpec môžeš skryť v ponuke `Stĺpce`.

## 7. Generovanie jázd

Generovanie spustíš len tlačidlom `Generovať jazdy (uprednostniť pracovné dni)` v súhrne plánu na záložke `Mesiac`. Samo sa nikdy nespustí. Ak chýbajú kilometre, tlačidlo ukazuje `Vygenerovať chýbajúcich N km`. Súkromné km zapneš políčkom pri tlačidle.

Generátor:

- dopĺňa len chýbajúce kilometre do cieľového nájazdu plánu, nič nemaže,
- uprednostňuje pracovné dni a sviatky vynecháva; len ak nie je voľný žiadny pracovný deň, použije aj ostatné dni,
- nevytvára služobné jazdy v dňoch, ktoré už majú ručnú jazdu,
- používa len zákazníkov povolených pre generovanie,
- drží dĺžku jazdy blízko skutočnej trasy tam a späť,
- pred dňom tankovania sa snaží mať nájazd, ktorý tankovanie vysvetľuje.

Ak je spolu km za mesiac (ručné, generované aj súkromné) o aspoň 1 km menej alebo viac než plán, aplikácia to napíše v upozornení po generovaní, napríklad `Spolu km za mesiac: 980, plán na mesiac: 1000 km (menej o 20 km).` Rozdiel medzi tankovaním a odhadovanou spotrebou väčší ako 10 l tiež.

## 8. Kontrola (report)

V kroku `Kontrola` tlačidlo `Načítať report znova` ukáže:

- `Cieľový nájazd (plán)` a `Služobný cieľ po odpočte súkromných km`,
- `Zaznamenaný nájazd spolu (vrátane súkromných)`, `Služobné km (evidované)` a `Súkromné km`,
- jeden riadok o pláne: `Chýbajúci nájazd`, `Prekročený nájazd` alebo `Nájazd v súlade s plánom` (kým nie je zadaný konečný stav tachometra, je namiesto neho veta `Konečný stav tachometra zatiaľ nie je zadaný (alebo je mesiac 0 km). Rozdiel voči plánu sa nehodnotí, plán nie je overený.`),
- `Natankované`, `Odhad spotreby podľa plánu`, `Rozdiel medzi natankovaným a odhadom`, `Priemerná spotreba` a `Počet jázd`.

## 9. Exporty

Exporty v kroku `Export` (alebo v ponuke `Export`) patria k vybranému plánu. Súbor sa stiahne priamo zo stránky, nový panel sa neotvára. Tlačidlo počas sťahovania ukazuje `Sťahujem…`. Ak ti medzitým vypršalo prihlásenie, objaví sa prihlasovacia obrazovka. Keď sa sťahovanie spustí, aplikácia napíše `Sťahovanie sa spustilo.` Ak sa súbor nedá vytvoriť, aplikácia napíše dôvod.


- `Jazdy plánu (CSV)`: jazdy plánu. Stĺpce: `Meno vodiča`, `ŠPZ`, `Dátum cesty`, `Km na začiatku`, `Km na konci`, `Účel cesty`, `Štartová adresa`, `Cieľová adresa`, `Vzdialenosť (km)`.
- `Jazdy plánu (Excel)`: kniha jázd v excelovej šablóne. Obsahuje všetkých 12 mesačných hárkov `MM_<rok>`. Jazdy sú vyplnené v mesiacoch, v ktorých má vozidlo plán. Hárky mesiacov bez plánu ostanú bez jázd, ale v hlavičke majú rok exportu a názov spoločnosti z `Nastavení` (ak nie je názov, políčko ostane prázdne). Ak má mesiac viac ako 34 jázd, tabuľka sa predĺži.
- `Plán s tankovaniami (Excel)`: to isté a navyše hárok `Tankovania` s tankovaniami celého roka.
- `Report (CSV)`: čísla z kontroly.

V záložke `Jazdy` sú tlačidlá `Export filtrovaných jázd (CSV)` a `Export filtrovaných jázd (Excel)`. Exportujú len jazdy, ktoré zodpovedajú filtru. Excel z filtra je jedna jednoduchá tabuľka v hárku `Kniha jázd`, nie šablóna.

Stavy tachometra „Km na začiatku“ a „Km na konci“ sa v exportoch počítajú od počiatočného stavu plánu postupne cez jazdy podľa dátumu.

Každý mesačný hárok v Exceli (aj bez plánu) má nastavenú tlač: A4 na šírku, jedna strana na šírku, výška podľa počtu riadkov a hlavička tabuľky sa opakuje na ďalších stranách. Hárok `Tankovania` je tiež A4 na šírku. Dlhé texty v bunkách sa zmenšia, aby sa vošli. Ako sa hárok vytlačí na konkrétnej tlačiarni, aplikácia nezaručuje.

## 10. Logo a vodotlač

Do `Nastavení` môžeš zadať adresu loga a stlačiť `Uložiť nastavenia`. Alebo logo nahraj zo súboru: tlačidlom `Vybrať súbor` vyber obrázok (kým nič nevyberieš, stojí vedľa `Nevybraný súbor`) a stlač `Nahrať logo zo súboru`. Podporované sú PNG, JPG, JPEG, WEBP a SVG. Logo smie mať najviac 2 MB. Nahradené logo sa ukáže hneď, prehliadač si ho vyžiada znova pri každom načítaní stránky (pri bežnom logu je to lacné).

- Logo je v rohu aplikácie a ako slabá šikmá vodotlač na pozadí.
- Bez vlastného loga, alebo ak sa vlastné nenačíta, sa použije predvolené logo.
- Súbor nahratého loga sa do zálohy neukladá, ukladá sa len jeho adresa; po preinštalovaní alebo presune aplikácie môže zmiznúť a ostane predvolené logo, vtedy ho nahraj znova.

## 11. Filtrovanie a výber

V karte `Zoznam plánov` (krok `Plán` na záložke `Mesiac`, tlačidlo `Filtrovať`) a v záložke `Jazdy` (tlačidlo `Načítať jazdy`) filtruješ podľa vozidla, vodiča, roka a mesiaca. Pri jazdách aj podľa druhu: všetky, len ručné, len generované služobné, len súkromné. Riadky vyberáš zaškrtnutím. Klik so Shiftom označí celý rozsah.

## 12. Úprava a mazanie

Záznam otvoríš na úpravu tlačidlom `Upraviť`. Jazdu alebo tankovanie v zozname na `Mesiaci` otvoríš kliknutím na riadok. Na riadok môžeš prejsť aj klávesnicou a otvoriť ho klávesom Enter alebo medzerníkom. V okne jazdy a tankovania je aj tlačidlo `Zmazať`. Ostatné záznamy zmažeš tlačidlom `Zmazať` v riadku zoznamu.

- Pred zmazaním sa aplikácia spýta a pri jazde a tankovaní uvedie dátum a kilometre alebo litre, aby bolo jasné, čo sa maže.
- Hromadné mazanie sa pýta s počtom záznamov. Ak sa niektoré riadky nedali zmazať, aplikácia napíše napríklad `Zmazané: 2. Preskočené: 3 (2× používa sa v mesačných plánoch, je hlavným vodičom vozidla).` Takto to vyzerá pri vodičoch, dôvod je uvedený pri každom preskočenom riadku a rovnaké dôvody sa spočítajú. Preskočiť sa môžu len autá, vodiči a zákazníci.
- Chyba pri poli sa ukáže priamo pri ňom a aj v správe: v pruhu pod horným panelom, a keď je otvorené okno, v riadku na vrchu okna. Obyčajný výsledok v pruhu zmizne po asi 6 sekundách. Chyba v pruhu zostane, kým ju nezavrieš tlačidlom `×`, kým ju nenahradí nová správa, kým neprepneš záložku alebo kým hore nezmeníš vozidlo, rok či mesiac tak, že sa vyberie iný plán. Správa v okne sa sama neskryje.
- Po uložení nového záznamu sa hore na chvíľu zobrazí krátka správa, napríklad `Auto bolo uložené.`, `Vodič bol uložený.`, `Zákazník bol uložený.`, `Mesačný plán bol uložený.`, `Tankovanie bolo uložené.` alebo `Jazda bola uložená: 5. 3. 2026, 12 km`.
- Ak by úprava auta alebo vodiča dala rovnakú ŠPZ alebo rovnaké číslo preukazu, ako už má iný záznam, aplikácia úpravu odmietne a napíše napríklad `Vozidlo so ŠPZ AB123CD už existuje` alebo `Vodič s číslom preukazu 123456 už existuje`. Rovnaká správa príde aj pri zakladaní nového záznamu.

## 13. Import zákazníkov z CSV

V `Nastaveniach` v karte `Import zákazníkov` tlačidlom `Vybrať súbor` vyber súbor CSV. Vedľa tlačidla je názov súboru, kým nič nevyberieš, stojí tam `Nevybraný súbor`. Stĺpce sa rozpoznajú podľa hlavičky: `name` alebo `nazov`, `address` alebo `adresa` a nepovinne `distance_from_base_km`, `distance_km` alebo `vzdialenost_km`. Hlavička s diakritikou, napríklad `Názov`, sa automaticky nerozpozná: stĺpec vyber v zozname. To platí aj vtedy, ak sa stĺpce volajú inak. Súbor netreba upravovať.

Import spustíš takto: vyber súbor tlačidlom `Vybrať súbor`, podľa potreby vyber tri stĺpce v zoznamoch pod ním a stlač `Importovať CSV`. Oddeľovač môže byť čiarka aj bodkočiarka: vyberie sa ten, ktorý rozdelí hlavičku na viac stĺpcov, pri rovnosti čiarka. Čo je v úvodzovkách, ostáva v jednom stĺpci, aj keď tam je čiarka alebo bodkočiarka. Úvodzovka v strede názvu stĺpca je obyčajný znak.

Súbor môže mať najviac 2 MB a 1000 riadkov s údajmi (bez hlavičky). Väčší súbor aplikácia odmietne (`Súbor CSV je príliš veľký, najviac je 2 MB`, resp. `Súbor CSV má príliš veľa riadkov (viac ako 1000), najviac je 1000 dátových riadkov`) a nič sa neuloží. Súbor musí byť v kódovaní UTF-8. Ak nie je, aplikácia napíše `Súbor CSV nie je v kódovaní UTF-8. V Exceli ho ulož ako „CSV UTF-8“.`

- Zákazník s rovnakým názvom a adresou sa neduplikuje, len sa mu zmení vzdialenosť. Ak sa ten istý zákazník nachádza v súbore dvakrát, druhý výskyt sa vynechá a v zozname problémov je `duplicita v súbore`.
- Názov môže mať najviac 128 znakov a adresa najviac 256. Dlhší riadok sa vynechá s dôvodom a ostatné sa naimportujú.
- Vzdialenosť, ktorú nemožno prečítať (napríklad `abc`) alebo ktorá nie je väčšia ako 0, urobí z riadka chybný riadok: nenaimportuje sa a odhadom sa nenahradí.
- Ak je bunka vzdialenosti prázdna a je zadaná adresa základne, aplikácia ju odhadne cez verejné mapové služby. Každý odhad vyžaduje spojenie s mapovými službami cez internet, preto import mnohých riadkov bez vzdialenosti môže trvať dlho.
- Po importe aplikácia napíše počty, napríklad `Import dokončený: vytvorené 5, aktualizované 2, chybné 2.` Za nimi uvedie prvých päť riadkov s problémom a dôvodom, napríklad `Riadky s problémom: riadok 3: chýba názov alebo adresa; riadok 7: vzdialenosť chýba a automatický odhad zlyhal.` Ak ich je viac, pripojí `a ďalších N.` Číslo riadku je poradie záznamu v súbore: hlavička je riadok 1 a úplne prázdne riadky sa nerátajú. Zoznam problémov ukazuje prvých pár riadkov, `N` v texte `a ďalších N` je počet ďalších riadkov s problémom.

## 14. Dni pracovného voľna

Štátne sviatky Slovenskej republiky sa pre rok doplnia automaticky. Generátor v tie dni nevytvára služobné jazdy, pokiaľ v mesiaci ostáva voľný pracovný deň. Súkromné jazdy dáva na dni, v ktoré už je zapísaná služobná jazda, aj keď je to sviatok. Ak v pláne nie je žiadna služobná jazda, dá ich na dni, v ktoré by inak vytváral služobné jazdy. V `Nastaveniach` môže správca pridať aj vlastný deň voľna. Zmazaný štátny sviatok sa pri ďalšom načítaní roka vráti. Zoznam dní voľna má pevnú výšku a posúva sa vo vlastnom rámčeku, preto strana nie je dlhá, ani keď je dní veľa. Rok musí byť od 1970 do 2100.

## 15. Záloha a obnova

V `Nastaveniach` v časti `Záloha a obnova` zálohuješ aj obnovuješ. Zálohu urob pred väčšou zmenou. Súbor ulož mimo počítača, na ktorom aplikácia beží.

**Záloha.** V časti `Export` zaškrtni sekcie (nastavenia, vodiči, autá, zákazníci, plány, jazdy, tankovania, sviatky) a stlač `Exportovať vybrané sekcie (JSON)`. Súbor JSON sa stiahne priamo zo stránky.

**Obnova.** Zálohu a obnovu robí správca. V časti `Import` tlačidlom `Vybrať súbor` vyber súbor zálohy, zaškrtni sekcie a podľa potreby zapni voľbu `Nahradiť existujúce jazdy a tankovania`. Voľba je na začiatku vypnutá. Pod ňou je riadok, ktorý vždy napíše, čo sa pri tvojom výbere stane, a to isté sa ťa aplikácia spýta pred spustením. Obnova sa spustí tlačidlom `Importovať vybrané sekcie`. Sú tri spôsoby:

- **Doplnenie** (voľba vypnutá): `Vybrané sekcie sa zlúčia so súčasnými dátami, bez mazania.` Nič sa nemaže, údaje zo súboru sa len pridajú alebo aktualizujú.
- **Nahradenie jázd a tankovaní** (voľba zapnutá a vybrané len niektoré sekcie): `Nahradia sa jazdy a tankovania z plánov v súbore, ostatné sekcie sa zlúčia.` Pri zaškrtnutých sekciách `Jazdy` a `Tankovania` sa jazdy a tankovania tých plánov, ktoré sú v súbore, nahradia údajmi zo súboru. Ostatné vybrané sekcie sa len doplnia.
- **Úplná obnova** (voľba zapnutá a zaškrtnutých všetkých osem sekcií): `Úplná obnova: celá databáza sa nahradí obsahom súboru.` Riadok je červený a pod ním je červené upozornenie `Úplná obnova zmaže všetky aktuálne dáta a nahradí ich súborom.` Súbor musí byť úplná záloha (nastavenia, vodiči, autá, zákazníci, plány, jazdy a tankovania; sviatky sú voliteľné). Ak čosi chýba, aplikácia obnovu odmietne a nič sa nezmení. Číslo, ktoré nie je konečné alebo sa nedá prečítať, aplikácia odmietne tiež a nič sa nezapíše: ak je zapísané ako text, text pomenuje sekciu, riadok a pole, holé NaN alebo nekonečno odmietne celý súbor bez udania miesta. Poškodená sekcia (nie je to zoznam záznamov) sa odmietne tiež. Pri inej chybe napíše všeobecný text a nič sa nezmení. Ak záznam v aplikácii obsahuje neplatné číslo, záloha sa nevytvorí a text pomenuje prvý takýto záznam. Ak súbor sviatky nemá, ostanú tie, ktoré v aplikácii už sú.

Sekcia, ktorá je zaškrtnutá, ale súbor ju neobsahuje, sa preskočí. Údaje sa pri doplnení priraďujú podľa ŠPZ, čísla preukazu, mena a adresy zákazníka, mesiaca plánu a dátumu sviatku. Záznam, ku ktorému súbor nemá nadradený záznam, sa preskočí. Používatelia a ich heslá nie sú súčasťou zálohy a obnova ich nikdy nemení.
