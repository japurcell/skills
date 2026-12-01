from commands import render
from footer import footer


assert render("preview", "draft") == "Preview: draft"
assert footer(" Draft ") == "[Draft]"
