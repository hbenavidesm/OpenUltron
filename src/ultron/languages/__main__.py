"""`python -m ultron.languages es`: save the language Ultron speaks and shows."""

from __future__ import annotations

import sys


def main(argv: list[str]) -> int:
    from ultron import first_run, languages

    if len(argv) != 1 or not (code := languages.code_of(argv[0])):
        known = ", ".join(f"{c} ({p['name']})" for c, p in languages.packs().items())
        print(f"usage: python -m ultron.languages CODE\nlanguages: {known}")
        return 2
    values = first_run.read_keys()
    values["ULTRON_LANGUAGE"] = code
    path = first_run.write_keys(values)
    print(f"ULTRON_LANGUAGE={code} -> {path}")
    print("Reinicia Ultron." if code == "es" else "Restart Ultron.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
