"""Two-speaker live presentation. Run against the demonstration profile."""

from pathlib import Path
import sys
import os

sys.path.insert(0, str(Path(__file__).parent / "src"))
from mediator import execute, SourceError
from verification import verify


def pause(heading):
    input("\nEnter to continue... ")
    print("\n" + heading + "\n" + "-" * len(heading))


def present():
    if (
        os.getenv("MONGO_DATABASE") != "p2_demo_lisbon"
        or os.getenv("ES_REVIEW_INDEX") != "p2-demo-reviews"
        or os.getenv("ES_PEOPLE_INDEX") != "p2-demo-people"
    ):
        sys.exit("Load the demo profile with . ./database/demo.ps1 first.")
    print("Lisbon | Choosing a stay near food and culture")
    print("Gonçalo Serafim and Tiago Vailant | Data Modelling and Integration")
    print(
        "MongoDB offers and Elasticsearch reviews meet PostgreSQL visits and the BaseX catalogue."
    )
    pause("What can guests find near listing 6499?")
    local = execute(["Q01", "Q02"], "6499", 3)
    for code, field in [("Q01", "venue"), ("Q02", "place")]:
        print(code, local[code]["count"], "matches within 400 metres")
        for r in local[code]["rows"]:
            print(f"  {r['distance_m']:6.1f} m   {r[field].strip()}")
            if code == "Q02":
                print("          ", r["sid"], r["phone"] or "no usable phone")
    pause("What changes when the guest needs Wi-Fi and space for three?")
    print("Q10 requires two mentions of quiet or peaceful and a cultural contact.")
    print("Two nearby Portuguese restaurants must each score at least 4.2.")
    result = execute(["Q10", "Q12"], "6499", 15)
    print(result["Q10"]["count"], "offers on 15 January 2027 for up to EUR 180")
    for r in result["Q10"]["rows"][:3]:
        print(
            f"  {r['title']:10} EUR {r['eur']:5.0f}   {r['place'].strip()}   {r['restaurants']} restaurants"
        )
        print(
            "          ", r["matches"], "matching reviews, museum or monument phone", r["phone"]
        )
    pause("What did the group visit, and where might they stay next time?")
    for r in result["Q12"]["rows"]:
        if r["pid"] == "1":
            print(
                r["lisbon_time"][:16],
                r["destination"].strip(),
                "  Suggested stay: " + r["title"] if r["title"] else "",
            )
    pause("Can we confirm that the reviewer stayed here?")
    for key in ["demo-6499-0", "demo-6499-1"]:
        print(key, verify(key))
    pause("Which questions still work when the review index goes offline?")
    old = os.environ.get("ES_URL")
    os.environ["ES_URL"] = "http://127.0.0.1:1"
    try:
        try:
            execute(["Q10"], "6499", 1)
        except SourceError as exc:
            print("Q10", exc)
        print("Q01 still finds", execute(["Q01"], "6499", 1)["Q01"]["count"], "restaurants.")
    finally:
        if old is None:
            del os.environ["ES_URL"]
        else:
            os.environ["ES_URL"] = old


if __name__ == "__main__":
    present()
