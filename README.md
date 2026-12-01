# Teatr, opera i balet w Polsce

Prosta strona z nadchodzącymi spektaklami teatralnymi, operami, baletami i musicalami w największych miastach: Warszawa, Kraków, Wrocław, Łódź, Poznań, Trójmiasto, Katowice i okolice (GZM) oraz Szczecin.

**Strona:** https://woland-it.github.io/teatry-polska/

## Jak to działa

- `index.html` – jednostronicowa strona (zakładki miast, filtr rodzaju: Teatr / Opera / Balet i taniec / Musical i operetka), czyta dane z `data/shows.json`.
- `data/shows.json` i `data/shows.csv` – lista wydarzeń (data, godzina, miasto, tytuł, teatr/scena, rodzaj, link, źródło).
- `data/venues.json` – zapamiętane miasta teatrów z e-teatr.pl (ustalane z adresu na stronie spektaklu).
- `scripts/update.py` – pobiera dane (tylko biblioteka standardowa Pythona), usuwa minione wydarzenia, obejmuje bieżący miesiąc i dwa kolejne. Gdy któreś źródło nie odpowie, zostają jego poprzednie dane.
- `.github/workflows/update.yml` – GitHub Actions uruchamia skrypt co 3 dni (06:00 UTC) i zapisuje zmiany. Można też uruchomić ręcznie: zakładka **Actions → Aktualizacja repertuaru → Run workflow**.

## Źródła

- [e-teatr.pl](https://e-teatr.pl/) (Instytut Teatralny) – repertuary teatrów w województwach,
- [Teatr Wielki – Opera Narodowa](https://teatrwielki.pl/kalendarium/), [Opera Wrocławska](https://www.opera.wroclaw.pl/pl/repertuar), [Teatr Wielki w Poznaniu](https://opera.poznan.pl/pl/repertuar), [Opera Śląska](https://opera-slaska.pl/repertuar) – bezpośrednio, z rodzajem (opera/balet/operetka) i terminami na kilka miesięcy do przodu.

Większość teatrów publikuje repertuar tylko na bieżący miesiąc, więc dalsze miesiące to głównie opery. Rodzaj wydarzeń z e-teatr.pl jest przypisywany według teatru (opera, teatr muzyczny, teatr tańca), więc może być przybliżony.

## Lokalnie

```
python3 scripts/update.py
python3 -m http.server   # i otwórz http://localhost:8000
```
