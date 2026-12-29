# Sales export

Writes all sales into one file for our accountants. It runs every night.

```python
summary = export_sales("sales.db", "/srv/accounting/sales.csv")
summary   # Summary(sales=2, cents=13890, sha256="…")
```

The file looks like this. The first line says how many sales follow, and their total.

```
# sales=2 cents=13890
day,id,shop,item,pieces,cents
2026-03-01,1,Porto,Floor lamp,1,4990
2026-03-02,2,Lisbon,"Chair, oak",1,8900
```

- The sales are sorted by day, and then by number.
- The accounting program looks into its folder all the time and takes `sales.csv` as soon as it is
  there. So the file has to be complete from its first moment. If the program is still reading the
  file of the night before, it must be able to finish that one.
- If something goes wrong, `export_sales` raises. The file of the night before then stays as it
  was. Either way, nothing else is left in the folder.
- Our shops in other time zones keep selling during the export. The first line has to fit the lines
  below it all the same. Their sales can wait for a moment, but not for the whole export.
- `sha256` is that of the finished file. We send it to the accountants.
- The server is small and runs many other programs. The export may use 5 MB for its data, and that
  has to be enough however many sales there are.

`python3 -m unittest` runs the tests.
