"""Centralised privacy/GDPR text shown inside the GUI.

Single source of truth for what the app tells the user about their data
before asking for AquaControl credentials. Kept in sync by hand with
../PRIVACY.md (which is the same content, for people browsing the repo on
GitHub rather than running the app).
"""

from __future__ import annotations

PRIVACY_SUMMARY_NL = (
    "Je e-mailadres en wachtwoord worden gebruikt om je automatisch aan te "
    "melden bij AquaControl - net als wanneer je zelf inlogt. Je wachtwoord "
    "wordt NOOIT als platte tekst bewaard: het gaat rechtstreeks naar de "
    "beveiligde sleutelhanger van Windows (Credential Manager). Gegevens "
    "van je EHEIM-toestellen worden gesynchroniseerd naar je eigen, "
    "beveiligde AquaControl-account (EU-servers)."
)

PRIVACY_TEXT_NL = """PRIVACYVERKLARING - AQUACONTROL BRIDGE
Laatst bijgewerkt: 10 augustus 2026

WIE IS VERANTWOORDELIJKE?
Christophe Champseix, ontwikkelaar en beheerder van AquaControl
(aquacontrol.champseix.be). Contact: via Support in de AquaControl-app, of
per e-mail op christophe.champseix@gmail.com.

WELKE GEGEVENS VERWERKT DE BRIDGE?
- E-mailadres en wachtwoord van je AquaControl-account, enkel om je
  automatisch aan te melden bij AquaControl.
- Gegevens van je EHEIM-toestellen (naam, model, instellingen, status),
  om ze te kunnen tonen en bedienen in de app.

Geen extra profilering, geen tracking, niets gedeeld met derde partijen
buiten AquaControl zelf en je eigen EHEIM-hub.

WAAR WORDEN DEZE GEGEVENS BEWAARD?
- Je wachtwoord wordt NOOIT in platte tekst op je computer opgeslagen: het
  gaat via de beveiligde sleutelhanger van je besturingssysteem (Windows
  Credential Manager, versleuteld per gebruikersaccount). De bridge bewaart
  enkel je e-mailadres en niet-gevoelige instellingen in een gewoon
  tekstbestand (%APPDATA%\\AquaControlBridge\\config.json).
- Toestelgegevens en -status gaan via een beveiligde (TLS) verbinding naar
  de AquaControl-database (Supabase), gehost in de EU (Ierland). Enkel jij
  hebt toegang tot je eigen gegevens (rijbeveiliging in de database).
- De verbinding met je EHEIM-hub verloopt volledig lokaal op je eigen
  netwerk.

WAAROM?
Enkel om de functionaliteit te leveren waarvoor je de bridge installeert:
je EHEIM-toestellen bedienen vanuit AquaControl. Rechtsgrond: uitvoering
van de overeenkomst tussen jou en AquaControl (art. 6.1.b AVG/GDPR).

HOE LANG?
Lokaal: zolang de bridge geinstalleerd blijft, of tot je op "Verwijder
mijn gegevens op deze computer" klikt. In Supabase: zolang je
AquaControl-account bestaat.

JOUW RECHTEN
Je hebt recht op inzage, correctie en verwijdering. Lokale gegevens
verwijder je zelf met de knop "Verwijder mijn gegevens op deze computer".
Gegevens in AquaControl beheer je via de app zelf of via Support.

VRAGEN OF EEN KLACHT?
Via Support in de app of per e-mail. Je kan ook een klacht indienen bij de
Gegevensbeschermingsautoriteit (GBA) in Belgie, of de toezichthouder in
jouw land.

De volledige, steeds actuele versie staat in bridge/PRIVACY.md op GitHub.
"""
