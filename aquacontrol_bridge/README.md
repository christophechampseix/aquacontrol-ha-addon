# AquaControl EHEIM-bridge

EHEIM Digital-toestellen (professionel 5e, autofeeder+, thermocontrol+e, classicVARIO+e,
pHcontrol+e, classicLEDcontrol+e, ...) worden bestuurd via een lokale API die de
EHEIM-hub zelf aanbiedt op jouw thuisnetwerk (via mDNS, hostnaam `eheimdigital.local`).
AquaControl draait in de cloud en kan dat adres niet rechtstreeks bereiken — er is
geen netwerkpad van internet naar een toestel achter je router.

Deze kleine service lost dat op: je laat ze draaien op een altijd-aan toestel in
je eigen netwerk (Raspberry Pi, NAS, oude PC, ...). Ze verbindt met je EHEIM-hub
zoals de officiële EHEIM-app dat doet, en houdt AquaControl live gesynchroniseerd:
toestellen die je in AquaControl ziet en bediening die je daar uitvoert, gaan via
deze bridge naar je echte hardware.

## Niet technisch? Gebruik de Windows-installer

Ken je niets van Python, terminals of instellingsbestanden? Gebruik
**[WINDOWS_INSTALLATIE.md](./WINDOWS_INSTALLATIE.md)** — dubbelklikken op
één bestand, twee velden invullen (je AquaControl e-mail en wachtwoord),
klaar. De rest van dit bestand is voor wie liever zelf de hand aan de ploeg
slaat (Linux/Mac, Docker, systemd, of gewoon nieuwsgierig naar hoe het werkt).

## Wat wordt ondersteund

Volledige status + bediening voor:
- EHEIM professionel 5e (filter)
- EHEIM autofeeder+ (voederautomaat)
- EHEIM thermocontrol+e (verwarming)
- EHEIM classicVARIO+e (filter)
- EHEIM pHcontrol+e
- EHEIM classicLEDcontrol+e

Voor toestelfamilies die deze bridge (nog) niet expliciet kent, toont AquaControl
een "geavanceerd"-paneel met alle beschikbare commando's die de bridge zelf op het
toestel ontdekt — zo blijft alles bruikbaar, ook toekomstige EHEIM-toestellen.

## Installatie

Vereist: Python 3.11 of hoger, en een toestel dat continu aan staat en op hetzelfde
netwerk zit als je EHEIM-hub (WiFi of kabel maakt niet uit, zolang het dezelfde
lokale netwerk/VLAN is als je hub).

```bash
cd bridge
python3 -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install .
cp .env.example .env
```

Vul `.env` in:
- `SUPABASE_ANON_KEY`: te vinden in de Supabase-projectinstellingen van AquaControl
  (of vraag dit na als je dit project niet zelf beheert).
- `AQUACONTROL_EMAIL` / `AQUACONTROL_PASSWORD`: jouw normale inloggegevens voor
  aquacontrol.champseix.be. De bridge gebruikt dit enkel om zich lokaal bij
  Supabase aan te melden — dezelfde manier waarop de webapp dat doet.
- `EHEIM_HUB_HOST`: laat op `eheimdigital.local` staan tenzij mDNS niet werkt op
  jouw netwerk; vul dan het IP-adres van je hub in (te vinden in je router of in
  de officiële EHEIM-app onder toestelinstellingen).

Start de bridge:

```bash
aquacontrol-bridge
```

Bij een geslaagde start zie je de gevonden toestellen in de log, en verschijnen
ze automatisch in AquaControl onder **Apparaten**.

## Altijd laten draaien

**Met Docker** (aanbevolen op een NAS/server):

```bash
docker build -t aquacontrol-bridge .
docker run -d --restart unless-stopped --network host \
  --env-file .env --name aquacontrol-bridge aquacontrol-bridge
```

`--network host` is nodig zodat mDNS (`eheimdigital.local`) werkt; gebruik anders
een expliciet IP-adres in `EHEIM_HUB_HOST` en laat `--network host` weg.

**Met systemd** (Raspberry Pi/Linux), maak `/etc/systemd/system/aquacontrol-bridge.service`:

```ini
[Unit]
Description=AquaControl EHEIM-bridge
After=network-online.target

[Service]
WorkingDirectory=/pad/naar/bridge
ExecStart=/pad/naar/bridge/.venv/bin/aquacontrol-bridge
Restart=always
EnvironmentFile=/pad/naar/bridge/.env

[Install]
WantedBy=multi-user.target
```

Dan: `sudo systemctl enable --now aquacontrol-bridge`.

## Veiligheid en privacy (GDPR)

- **Windows-installatie (GUI):** je wachtwoord wordt nooit in platte tekst
  opgeslagen. Het gaat rechtstreeks naar de sleutelhanger van je
  besturingssysteem (Windows Credential Manager, versleuteld per
  gebruikersaccount) via de `keyring`-library. Het instellingenbestand
  (`config.json`) bevat enkel je e-mailadres en niet-gevoelige instellingen.
  Een knop **"Verwijder mijn gegevens op deze computer"** in de app
  verwijdert alles weer met één klik.
- **Technische installatie (.env/Docker/systemd):** hier staat het
  wachtwoord lokaal in `.env` op jouw eigen toestel, nooit in de cloud-app
  of in Git (dit bestand staat in `.gitignore`) — standaardpraktijk voor
  door jezelf beheerde servers.
- Logbestanden van de bridge bevatten nooit je wachtwoord.
- De bridge kan alleen jouw eigen aquariumgegevens lezen/schrijven — dezelfde
  rechten (RLS) als de webapp met jouw account. De Supabase-database staat in
  de EU (Ierland).
- Er hoeft niets van jouw thuisnetwerk naar buiten toe open te staan; de bridge
  legt zelf een uitgaande verbinding met Supabase, precies zoals een browser dat
  doet.
- Volledige privacyverklaring: **[PRIVACY.md](./PRIVACY.md)**.
