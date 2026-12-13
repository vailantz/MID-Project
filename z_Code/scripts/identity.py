"""Synthetic credentials shared at fixture creation, resolved locally thereafter."""

from owners import identity_document, validate_document

GUESTS = ("Pdf56e0ed6fbc515e30543020", "P50ce87bff85e0e9ec0aa3c9b", "P61d21db76c14df72cd745c00")


def credentials(document):
    key = validate_document(document)
    return dict(
        identity_document=document, document_key=key, document_keys=[key], previous_documents=[]
    )


def guest_document(i):
    return identity_document(10000000 + i, False, "2035-01-01")


def reviewer_identity(person, ordinal, issued):
    if person in issued:
        return credentials(issued[person])
    if person in GUESTS:
        return credentials(guest_document(GUESTS.index(person)))
    return credentials(identity_document(20000000 + ordinal, False, "2035-01-01"))


def review_fields(review):
    score = review["review_score"]
    scores = {}
    if score is not None:
        scores = {
            "cleanliness": score,
            "location": min(5, score + 1),
            "communication": max(1, score - 1),
        }
    return dict(
        reservation_id="B-" + review["review_id"],
        components=scores,
        status="published" if review["comments"] and review["date"] else "pending",
        changes=[],
        origin="import",
    )
