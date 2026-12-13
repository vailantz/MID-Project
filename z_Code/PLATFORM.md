# Booking and review commands

Run the [setup](README.md) once. Run these PowerShell examples from z_Code.
This is a local teaching system. Credentials and payments are simulated.
It assumes a trusted operator on one PC. Use the commands for writes.
Run the baseline tests before changing the loaded scenario.

## Read the two sources independently

~~~powershell
$py = ".\.venv\Scripts\python.exe"
$app = "scripts/platform_ops.py"
& $py $app mdb shortlist '@examples/january.json'
& $py $app mdb quote '@examples/week.json'
& $py $app mdb calendar '@examples/block.json'
& $py $app mdb history '@examples/listing.json'
& $py $app es trends '@examples/listing.json'
& $py $app es suspicious
& $py $app es review '@examples/review.json'
& $py scripts/ingest.py --search quiet --since 2025-01-01
~~~

The shortlist filters Lisbon offers for Wi-Fi and rating >= 4.8. For any location,
use available with start, end and guests for the first ten matches in ID order.
Calendar and price reads accept an optional as_of date (UTC day end).
The calendar starts on 1 January 2026. The initial tariff covers nights through
31 December 2030. The dates form a half-open interval of at most 366 nights.
All amounts are EUR cents. The 6499 example initially totals 101585.
The older --properties and --quotes commands inspect imported evidence only.

## Write a booking and reverse it

The examples use July 2027. Choose future dates if necessary. A pending
request fixes terms. A successful confirmation allocates nights. A conflicting
request must be checked again. The helper sends a JSON payload using a temporary
file so Windows PowerShell preserves quotes.

~~~powershell
function Invoke-LocalPlatform($source, $action, $body) {
    $file = [IO.Path]::GetTempFileName()
    try {
        $body | ConvertTo-Json -Depth 10 | Set-Content -LiteralPath $file -Encoding UTF8
        & $py $app $source $action "@$file"
        if ($LASTEXITCODE) { throw "Command failed" }
    } finally { Remove-Item -LiteralPath $file }
}
$booking = & $py $app mdb book '@examples/book.json' | ConvertFrom-Json
$ref = @{listing_id="6499"; reservation_id=$booking.reservation_id}
Invoke-LocalPlatform mdb confirm $ref
$amount = $ref + @{cents=$booking.price.total}
Invoke-LocalPlatform mdb charge $amount
Invoke-LocalPlatform mdb refund $amount
Invoke-LocalPlatform mdb cancel $ref
~~~

For a completed stay use complete with $ref after checkout and full payment.
The ledger keeps settled charges and refunds. The following commands manage
inventory and report the owner's net receipts for completed stays checking out
during May. Occupancy counts confirmed and completed nights over those nights
plus the available nights.

~~~powershell
$ledger = & $py $app mdb history '@examples/listing.json' | ConvertFrom-Json
Invoke-LocalPlatform mdb portfolio @{owner_id=$ledger.owner_id; start="2026-05-01"; end="2026-06-01"}
& $py $app mdb block '@examples/block.json'
& $py $app mdb unblock '@examples/block.json'
& $py $app mdb rate '@examples/rate.json'
Invoke-LocalPlatform mdb status @{listing_id="6499"; status="suspended"}
Invoke-LocalPlatform mdb status @{listing_id="6499"; status="active"}
~~~

Archived is the third listing status. The rate file sets nightly cents, one
cleaning fee, stay limits and a percentage discount from night counts of seven.
The latest applicable rule wins per night. Rules can cover different seasons.

## Submit, publish and edit

~~~powershell
$r = & $py $app es submit '@examples/submit.json' | ConvertFrom-Json
Invoke-LocalPlatform es revise @{review_id=$r.review_id; action="published"}
Invoke-LocalPlatform es revise @{review_id=$r.review_id; action="edit"; person_id=$r.person_id; comments="Quiet at night."; components=$r.components}
Invoke-LocalPlatform es review @{review_id=$r.review_id}
~~~

Submit once per booking reference. P1 accepts the reference locally. Verifying
the stay against MongoDB belongs to P2. Moderators can use published, hidden or
rejected. Edits go back to pending and remove stale vectors. To encode new text
run scripts/nlp.py with the embedding environment described in the README.
Run it after writes finish. Imported vectors are a baseline archive.

## Identify and renew

~~~powershell
& $py $app mdb identify '@examples/identity.json'
& $py $app es identify '@examples/identity.json'
& $py $app mdb renew '@examples/renew.json'
& $py $app mdb identify '@examples/identity.json'
& $py scripts/ingest.py --renewals --as-of 2026-11-13
~~~

Each source keeps previous credentials searchable. Use es renew to change only
the ES account. The same account can have different current documents after
one renewal. An issuer/type/number key cannot be reassigned. The example
uses a fictional British passport. Owner records store the opening snapshot.
Use --owner-id for the current profile and activity. The portfolio command
reports activity for the specified period.

## Checks

Run scripts/test_platform.py on a fresh load. It copies fixture documents into
disposable stores, tests conflicting writes and moderation, then saves aggregate
results in evidence. It leaves the original bookings and reviews unchanged.
Setup installs calendars automatically. A manual rebuild follows data.py,
ingest.py --reset, platform_ops.py mdb install, then embeddings.py import.

