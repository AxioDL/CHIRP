# CHIRB records in CHIRM

The catalog in `chirm.json` describes the binary-backed tables of a `chirp_model`.
Regenerate it with `python3 tools/generate_chirm_schema.py`. Add `--check` to
test a checkout for drift. Registration supplies each FourCC, the binary section
class supplies its chunk order, and the GX headers supply enum values and record
members. The generator describes the positional projection for records assembled
from multiple chunks.

Each table uses the ordinary CHIRM section, count and row syntax. The order of
fields in a catalog record is the order of values in its row or nested tuple.
Array brackets apply from left to right. For example, `f32[12][]` is a tuple of
row-major 3-by-4 matrices. A GX enum accepts a named enumerator or a byte value.
Hexadecimal strings carry texture and palette bytes. A userdata value is null,
a boolean, signed 64-bit integer, double, string, or a tuple of (key, value)
pairs. Tuples retain the keys even when the names contain punctuation or spaces.

The optional `@chirp` namespace contains the file version. Each table can carry
its section version as a property. Both default to (0, 1). Other namespaces map
to named userdata tuples. A skin section has one row containing both its binding
list and its inverse bind matrices. Each mesh primitive contains a tuple per
vertex, in triangle order; each vertex lists its indices in GX attribute order.

```text
chirp_model
@chirp { version = (0, 1) }
%joints%
version = (0, 1)
count 1
%{ "Root", 65535, (), 0, (0, 0, 0), (0, 0, 0, 1), (1, 1, 1) }%
```
