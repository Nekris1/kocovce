# Kočovce – dôležité kontakty (neoficiálna stránka)

Verejná stránka: https://nekris1.github.io/kocovce-kontakty/

Neoficiálny mobilný prehľad kontaktov obecného úradu Kočovce, úradných hodín, pošty, vývozu odpadu a oznamov.
Nie je prevádzkovaný Obcou Kočovce. Údaje sa preberajú z oficiálneho webu https://www.kocovce.sk/.

## Automatická aktualizácia
GitHub Actions (`.github/workflows/update.yml`) každý pondelok o 04:00 UTC spustí `build.py`. Skript stiahne
aktuálne údaje z kocovce.sk, vygeneruje `index.html` zo šablóny `template.html` a stránku nasadí.
Ak sa niektorú časť nepodarí overiť, ostane posledná overená verzia (z `data.json`) a stránka zobrazí upozornenie.

Ručné spustenie: karta **Actions** → *Týždenná aktualizácia a nasadenie* → **Run workflow**.

Úpravy vzhľadu robte v `template.html`, nie v `index.html`.
