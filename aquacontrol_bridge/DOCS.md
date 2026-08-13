# AquaControl Bridge — Home Assistant add-on

Dit is dezelfde bridge als de Windows-versie, maar dan als achtergrondservice
op je Home Assistant-toestel — handig als dat 24/7 aanstaat (Raspberry Pi,
NAS, mini-pc) en je liever niet afhankelijk bent van een Windows-pc die uit
kan staan.

## Voor je start

- Zorg dat je EHEIM Digital-hub op hetzelfde netwerk zit als je Home
  Assistant.
- Je hebt je gewone inloggegevens van [aquacontrol.champseix.be](https://aquacontrol.champseix.be)
  nodig (e-mail + wachtwoord).
- **Draai niet tegelijk de Windows-bridge én deze add-on.** Beide proberen
  dezelfde apparaten en opdrachten te verwerken — dat werkt niet fout, maar
  is dubbel werk en kan opdrachten twee keer laten uitvoeren. Kies er één.

## Configuratie

Open het tabblad **Configuratie** van deze add-on en vul in:

- **aquacontrol_email** / **aquacontrol_password** — je AquaControl-account.
- **eheim_hub_host** — standaard `eheimdigital.local`. Werkt dat niet op je
  netwerk, vul dan het IP-adres van je hub in (te vinden in de officiële
  EHEIM-app onder de hub-instellingen).
- **status_poll_seconds** / **command_poll_seconds** — hoe vaak (in
  seconden) de bridge apparaatstatussen ververst en checkt op nieuwe
  bedieningsopdrachten vanuit AquaControl. De standaardwaarden (20 en 5)
  werken voor vrijwel iedereen.

Sla op, start de add-on, en controleer het tabblad **Log**: je zou moeten
zien dat er wordt aangemeld en dat de hub gevonden is. Zet **"Start on
boot"** aan zodat hij automatisch weer opstart na een herstart van Home
Assistant.

## Wat deze add-on wel en niet doet

Deze add-on praat rechtstreeks met je EHEIM-hub over het lokale netwerk
(niet via Home Assistant's eigen EHEIM-integratie) en synchroniseert
apparaatstatussen en bedieningsopdrachten met AquaControl — precies wat de
Windows-bridge ook doet. Home Assistant zelf hoeft dus geen EHEIM-entiteiten
te hebben; die zijn voor deze add-on niet nodig.
