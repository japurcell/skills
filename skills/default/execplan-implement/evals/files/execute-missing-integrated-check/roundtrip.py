from producer import export
from consumer import ingest

for original in ["café", ""]:
    assert ingest(export(original)) == original
print("Round trip passed for populated and empty names.")
