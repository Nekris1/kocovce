# Kočovce – dôležité kontakty (neoficiálna stránka)

Verejná stránka: https://nekris1.github.io/kocovce-kontakty/

Neoficiálny mobilný prehľad kontaktov obecného úradu Kočovce, úradných hodín, pošty, vývozu odpadu a oznamov.
Nie je prevádzkovaný Obcou Kočovce. Údaje sa preberajú z oficiálneho webu https://www.kocovce.sk/.

## Aktualizácia údajov (ručne)
Web kocovce.sk blokuje servery GitHubu (hCaptcha), preto sa údaje aktualizujú ručne z počítača:

```bash
cd "$(mktemp -d)" && gh repo clone Nekris1/kocovce-kontakty . -- -q && ./update.sh
```

`build.py` stiahne aktuálne údaje, vygeneruje `index.html` zo šablóny `template.html` a po pushnutí ho
GitHub Actions nasadí na GitHub Pages. Ak niektorú časť nejde overiť, ostane posledná overená verzia z `data.json`.

Úpravy vzhľadu robte v `template.html`, nie v `index.html`.
