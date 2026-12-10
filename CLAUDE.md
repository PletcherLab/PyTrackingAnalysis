# pyTrack: notes for agents

The user guide is `README.md`; the decisions are in `docs/adr/`.

## Lab Hub integration: read before changing windows, commands, configs or labels

pyTrack is a Lab App: the lab's Lab Hub (`../PletcherLabHub`) opens it from a card and from step-by-step Wizards, and LabData (`../labdata_project`) files what it analyses. Read **`docs/LAB_HUB_INTEGRATION.md`** before you change any of these:
- `labapp.toml`;
- the commands it names, or how they read their arguments;
- the version;
- `tracking_config.yaml`, its `about:` section, `removed_regions.yaml`, a recording folder's `data/`, `tracking_member.yaml` or a Project's files;
- a button, tab, field or window title the Wizards quote.

In short:
- **`labapp.toml` stays true**, changed in the same commit as what it names. Never rename or remove the Windows `main` and `config` or the Lookup `version`. Keep `needs_folder = true` where it is.
- **The Handover:** `--person HANDLE` / `--person=HANDLE`, then `LABHUB_PERSON`; `--person=` means nobody. A folder is a bare path. The rules are pyLabKit's `labkit.handover` (`take_person`, `titled`).
- **With nothing handed over, behave exactly as before.** Existing tests pass unedited.
- **A Lookup prints only JSON to stdout.** It writes nothing, gives absolute paths, answers within seconds, and on failure ends stderr with a sentence a person can act on.
- **The version comes from git** (hatch-vcs and uv `cache-keys`), and is never typed. Never create a version tag.
- **One name and one badge:** pyTrack, in every window and report. Identifiers (package, commands, keys, columns) never change for it.
- **Carry no copy of another Lab App.** Never import another lab app or add it as a dependency. pyTrack's shared shell is pyLabKit, in `../pyLabKit`; don't copy shell code into pyTrack, change the library instead, following its `CLAUDE.md`. What pyTrack still holds from a sibling is listed in `MIRRORED.md`.
- **The files LabData reads or writes here are a shared contract** (`../labdata_project/specs/SOURCE_FORMATS.md`). Change them only together with LabData, and tell Scott.
- **Before renaming a label, search for it:** `grep -rn "Label" ../PletcherLabHub/src/labhub/wizards ../PletcherLabHub/src/labhub/help/content`. If it is quoted there, tell Scott.
- **Never edit `../PletcherLabHub` or `../labdata_project` from here.** Write what they need under **For the Lab Hub** or **For LabData** in your handoff note or changelog entry.
