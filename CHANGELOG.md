# Changes

X.Y.Z: a new Z only fixes bugs; a new Y changes the features and may change the
entries (each entry records the version that built it in `fb-version`).

- **1.1.1** (December 2026): bug fixes of 1.1.0.  Names in capitals: initials
  ("Jain, A.K."), given names ("Tony CY"), short family names ("PVS", "LE Meur") and
  organisations ({NVIDIA}) are no longer rewritten; only a family name all in capitals
  (MAEJIMA), and a given name when the whole name is in capitals.  A catalogue number of
  IEEE ("(Cat. No.PR00662)") or a volume of ACL ("(Volume 1: Long Papers)") at the end of
  a venue is no longer taken for its acronym (the venue found its string again).
- **1.1.0** (December 2026): 1654 more strings (IEEE, MDPI, Frontiers, Elsevier,
  Springer, Wiley, Taylor & Francis, SAGE, OUP, ACM, IOP, SPIE, IET and others; 3029
  in all), 38 more owners (IOP and IET among them: new names and keys for their
  venues); the series volume of every Springer book of dblp
  (`springer-volumes.tsv`); names and titles in capitals rewritten (with the
  acronyms of `acronyms.txt` kept); a venue ending in "(ACRONYM)" never takes the
  string of another acronym; a city only the same city (other names, state or
  country for the cities of the same name), no more a close name; the editions
  and LNCS volumes of the library brought up to date (older ICML, ICLR...).
- **1.0.0** (December 2026): the findbib library (`findbib lib`, packages, search
  databases); arXiv papers replaced by their published version; GitHub repositories;
  new names of the strings (`strings.bib`, `strings-short.bib`; the former ones in
  `legacy.bib`), each used only in the field of its type; keys ending with the venue
  and made of letters and digits only; paper numbers in `eid`; year and month of the
  issue, month and city of the conference; whole-word protection of proper names;
  `fb-version` instead of `d2b-version`; no more PDF downloads
  and no more abbreviations from the ISSN LTWA.
- **0.1.0** (November 2026): first version.
