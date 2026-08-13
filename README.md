# AquaControl add-ons for Home Assistant

This folder is the root of a **standalone Home Assistant add-on
repository**. It's staged here inside the main AquaControl project for
convenience, but it's meant to be pushed as-is to its own small, public
GitHub repository (name suggestion: `aquacontrol-ha-addon`), so that
`repository.json` ends up at that repository's root — that's what lets
people add it via **Settings → Add-ons → Add-on Store → ⋮ → Repositories**
in Home Assistant using just the repo URL, no manual file copying needed.

Once pushed, update `repository.json`'s `url` field to the real repo URL.

Contains one add-on today:

- **`aquacontrol_bridge/`** — connects EHEIM Digital devices to
  [AquaControl](https://aquacontrol.champseix.be), running 24/7 on whatever
  device hosts Home Assistant instead of depending on a Windows PC. See
  `aquacontrol_bridge/DOCS.md` for the add-on's own documentation, and
  `../HOME_ASSISTANT_ADDON.md` (in the main AquaControl repo) for the full
  non-technical install walkthrough.
