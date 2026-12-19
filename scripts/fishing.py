#!/usr/bin/env python3
"""🎣 The pond fishing game.

Runs when someone opens an issue titled "cast". Rolls a random catch, saves it
to data/fishing.json, rewrites the fishing section of README.md and writes the
reply for the angler to comment.md.

Env: ANGLER (issue author's login), ISSUE_NUMBER, REPO (owner/name).
Standard library only. Nothing the visitor typed is ever written to the README.
"""
import json, os, re, secrets, datetime

# name, emoji, rarity, flavour text
FISH = [
    ("Minnow",        "🐟", "common",    "Tiny, quick and very pleased with itself."),
    ("Shrimp",        "🦐", "common",    "It waves its little legs at you."),
    ("Old boot",      "🥾", "common",    "Someone's lost a boot. Still, it counts!"),
    ("Tropical fish", "🐠", "common",    "Stripy and a bit dramatic."),
    ("Crab",          "🦀", "uncommon",  "It pinches your line, then lets go."),
    ("Pufferfish",    "🐡", "uncommon",  "It puffs up when it sees you. Rude."),
    ("Seashell",      "🐚", "uncommon",  "You can hear the sea inside."),
    ("Octopus",       "🐙", "rare",      "It waves with all eight arms."),
    ("Squid",         "🦑", "rare",      "A splash of ink, and it's gone."),
    ("Sea turtle",    "🐢", "rare",      "It's older than this repo, and much wiser."),
    ("Shark",         "🦈", "epic",      "That fin from the top of the page? Found it."),
    ("Whale",         "🐋", "legendary", "The whole pond shakes. You didn't catch it; it let you say hi."),
    ("Golden koi",    "✨", "legendary", "The pond's oldest koi. Make a wish!"),
]
WEIGHT = {"common": 40, "uncommon": 18, "rare": 7, "epic": 3, "legendary": 1}
STARS = {"common": "⭐", "uncommon": "⭐⭐", "rare": "⭐⭐⭐", "epic": "⭐⭐⭐⭐", "legendary": "🌟🌟🌟🌟🌟"}
RANK = {r: i for i, r in enumerate(WEIGHT)}
COOLDOWN_MIN = 10
DATA, README = "data/fishing.json", "README.md"
START, END = "<!-- FISHING:START -->", "<!-- FISHING:END -->"


def roll():
    pool = [f for f in FISH for _ in range(WEIGHT[f[2]])]
    return pool[secrets.randbelow(len(pool))]


def section(log, repo):
    owner = repo.split("/")[0]
    cast_url = f"https://github.com/{repo}/issues/new?title=%F0%9F%8E%A3+cast&body=Just+press+%22Create%22+and+wait+a+moment+for+your+catch+%F0%9F%8E%A3"
    caught = {c["fish"] for c in log["catches"]}
    dex = " ".join(f[1] if f[0] in caught else "❔" for f in FISH)
    lines = [
        START,
        '<p align="center">',
        f'  <a href="{cast_url}"><img src="./assets/cast-button.svg" alt="Cast a line" width="260"></a>',
        "</p>",
        "",
        f'<p align="center"><sub>Tap the button, press <b>Create</b>, and the pond answers your issue with a catch in about a minute.</sub></p>',
        "",
    ]
    recent = log["catches"][-5:][::-1]
    if recent:
        lines += ["| | Catch | Rarity | Angler | When |", "|:-:|---|---|---|---|"]
        for c in recent:
            f = next(x for x in FISH if x[0] == c["fish"])
            lines.append(f'| {f[1]} | **{f[0]}** | {STARS[f[2]]} | [@{c["angler"]}](https://github.com/{c["angler"]}) | {c["date"]} |')
        lines.append("")
    else:
        lines += ["*The water is still. Be the first to cast a line!*", ""]
    best = max(log["catches"], key=lambda c: RANK[next(x for x in FISH if x[0] == c["fish"])[2]], default=None)
    stats = f'🎣 <b>{len(log["catches"])}</b> casts · 🧑‍🤝‍🧑 <b>{len({c["angler"] for c in log["catches"]})}</b> anglers'
    if best:
        bf = next(x for x in FISH if x[0] == best["fish"])
        stats += f' · 🏆 rarest so far: {bf[1]} <b>{bf[0]}</b> by {best["angler"]}'
    lines += [f'<p align="center">{stats}</p>', "", f'<p align="center"><b>Fishdex</b> ({len(caught)}/{len(FISH)})<br>{dex}</p>', END]
    return "\n".join(lines)


def main():
    angler = os.environ["ANGLER"]
    repo = os.environ["REPO"]
    if not re.fullmatch(r"[A-Za-z0-9-]{1,39}", angler):
        raise SystemExit("unexpected login")
    log = json.load(open(DATA)) if os.path.exists(DATA) else {"catches": []}
    now = datetime.datetime.now(datetime.timezone.utc)

    last = next((c for c in reversed(log["catches"]) if c["angler"] == angler), None)
    if last and now - datetime.datetime.fromisoformat(last["time"]) < datetime.timedelta(minutes=COOLDOWN_MIN):
        open("comment.md", "w").write(
            f"🎣 Easy there, @{angler}! The fish are still settling after your last cast. "
            f"Try again in a few minutes. 🫧")
        return

    name, emoji, rarity, flavour = roll()
    log["catches"].append({"fish": name, "angler": angler, "date": now.strftime("%b %d"), "time": now.isoformat()})
    log["catches"] = log["catches"][-500:]
    os.makedirs(os.path.dirname(DATA), exist_ok=True)
    json.dump(log, open(DATA, "w"), indent=1)

    readme = open(README).read()
    if START in readme and END in readme:
        readme = readme[:readme.index(START)] + section(log, repo) + readme[readme.index(END) + len(END):]
        open(README, "w").write(readme)

    first = sum(1 for c in log["catches"] if c["fish"] == name) == 1
    msg = [f"## 🎣 You caught a {emoji} **{name}**!", "", f"Rarity: {STARS[rarity]} *{rarity}*", "", f"> {flavour}"]
    if first:
        msg += ["", f"🆕 That's the **first {name}** anyone has caught in this pond. It's now in the Fishdex!"]
    msg += ["", f"Your catch is on the [pond log](https://github.com/{repo}#-cast-a-line). Thanks for fishing! 🫧"]
    open("comment.md", "w").write("\n".join(msg))


if __name__ == "__main__":
    main()
