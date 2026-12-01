from caption import caption

assert caption("  ") == "(untitled)"
assert caption(" Name ") == "Name"
