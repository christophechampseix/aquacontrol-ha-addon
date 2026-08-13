# AquaControl Bridge — Home Assistant add-on

Verbindt je EHEIM Digital-apparaten met [AquaControl](https://aquacontrol.champseix.be),
draaiend op je Home Assistant-toestel (Raspberry Pi, NAS, mini-pc, ...) in
plaats van op een Windows-pc die weleens uitstaat. Geen kennis van Python of
Docker nodig — dat regelt Home Assistant zelf.

## Installeren

1. Ga in Home Assistant naar **Instellingen → Add-ons → Add-on Store**.
2. Klik rechtsboven op de drie puntjes (⋮) → **Repositories**.
3. Plak deze link en klik op **Add** / **Toevoegen**:

   ```
   https://github.com/christophechampseix/aquacontrol-ha-addon
   ```

4. Sluit het venster. Onderaan de Add-on Store verschijnt nu
   **"AquaControl Bridge"**. Klik erop, dan op **Installeren**.
5. Ga naar het tabblad **Configuratie**, vul je AquaControl e-mail en
   wachtwoord in (dezelfde als op aquacontrol.champseix.be), en eventueel
   het IP-adres van je EHEIM-hub als `eheimdigital.local` niet werkt op
   jouw netwerk.
6. Ga naar **Info**, klik op **Start**, en zet **"Start on boot"** aan.
7. Check het tabblad **Log** — je zou een bevestiging moeten zien dat er
   werd aangemeld en de hub gevonden is.

Ga daarna naar **Apparaten** in AquaControl: je toestellen zouden zichtbaar
en bedienbaar moeten worden.

## Instellingen

| Optie | Uitleg | Standaard |
|---|---|---|
| `aquacontrol_email` | Je AquaControl-inlogmail | — |
| `aquacontrol_password` | Je AquaControl-wachtwoord | — |
| `eheim_hub_host` | Hostnaam of IP van je EHEIM-hub | `eheimdigital.local` |
| `status_poll_seconds` | Hoe vaak apparaatstatussen ververst worden | `20` |
| `command_poll_seconds` | Hoe vaak gecheckt wordt op nieuwe opdrachten | `5` |

Zie ook `aquacontrol_bridge/DOCS.md` voor dezelfde uitleg zoals die in de
add-on zelf te zien is.

## Niet dubbel draaien

Draai de Windows-bridge en deze add-on niet tegelijk voor hetzelfde account
— beide proberen dezelfde apparaten bij te werken. Kies er één.
