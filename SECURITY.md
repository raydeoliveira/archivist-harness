# Security

Did you find a hole in the programs? Please report it in private, through GitHub Security Advisories for `raydeoliveira/archivist-harness`.

- The programs make no network calls. They read and write only on your computer.
- What a program answers is read by the AI model that you use. If that model runs online, the answer leaves your computer.
- Never put a `vault/` folder, a `*.ged` file or `living_shield_patterns.json` into a public repository. `.gitignore` leaves them out. Only the invented trees in `practice/` belong here.
