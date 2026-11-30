# Ukol c. 3 - Agent s nastroji

Reseni zadani **Tvorba agenta s nastroji**.

Projekt pouziva **OpenAI Agents SDK**. Agent odpovida pres LLM a podle dotazu sam rozhoduje, zda pouzije nektery z dostupnych toolu.

## Architektura

```text
Uzivatel
   |
   v
OpenAI Agent (LLM)
   |
   +--> search_products / get_product / list_products --> SQLite
   |
   +--> calculate --> Python
   |
   v
Finalni odpoved
```

SDK zajistuje agentni smycku: model muze zavolat tool, dostane jeho vysledek a nasledne vytvori finalni odpoved.

## Pouzite technologie

- Python
- OpenAI Agents SDK
- SQLite
- python-dotenv

## Tooly

### Databazove tooly

- `search_products(query)` - vyhledavani podle nazvu nebo kategorie
- `get_product(name)` - detail konkretniho produktu
- `list_products(only_in_stock)` - seznam produktu, volitelne pouze skladem

Databaze `products.db` se vytvori automaticky pri prvnim pouziti a naplni se ukazkovymi daty.

### Vypocetni tool

- `calculate(a, b, operation)` - scitani, odcitani, nasobeni a deleni

## Instalace

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

Do souboru `.env` dopln:

```text
OPENAI_API_KEY=...
```

API klic se necommituje do GitHubu.

## Spusteni

```bash
python3 main.py
```

## Priklady dotazu

```text
Jake notebooky mame v databazi?
Ktery notebook je nejlevnejsi a je skladem?
Ktere produkty momentalne nejsou skladem?
Kolik stoji 3 kusy Monitor Office 24?
Najdi monitory a porovnej jejich ceny.
```

## Splneni zadani

- agent pouziva agentni framework
- odpovida pres LLM
- ma vice nastroju (toolu)
- pracuje s databazi SQLite
- obsahuje vypocetni tool
- LLM samo rozhoduje, kdy tool pouzit
- odevzdani je ve forme zdrojoveho kodu na GitHubu

Poznamka: MCP by bylo mozne doplnit jako dalsi vrstvu pro standardizovane externi tooly. Pro tento ukol jsou pouzity nativni function tooly OpenAI Agents SDK, aby byl projekt jednoduchy, samostatny a snadno spustitelny.


## Automaticke testy

Projekt obsahuje dva typy testu:

- `test_tools.py` overuje kalkulacku a SQLite databazove tooly bez volani LLM API.
- `test_agent.py` pouziva oficialni `ScriptedModel` z OpenAI Agents SDK a deterministicky overuje cely agentni cyklus: model vyzada tool -> SDK tool vykona -> vysledek se vrati modelu -> model vytvori finalni odpoved.

Spusteni:

```bash
pytest -v
```

Tyto testy nepotrebuji `OPENAI_API_KEY` ani API kredit.

## Manualni end-to-end test s OpenAI

Po nastaveni `OPENAI_API_KEY` spust:

```bash
python3 main.py
```

Doporuceny testovaci scenar:

```text
Ktere produkty momentalne nejsou skladem?
Ktery notebook je nejlevnejsi a je skladem?
Kolik stoji 3 kusy Monitor Office 24?
Najdi monitory a porovnej jejich ceny.
```

Ocekavane hodnoty z ukazkove databaze:

- mimo sklad: Notebook Travel 13 a USB-C Hub
- nejlevnejsi notebook skladem: Notebook Study 14 za 599 EUR
- 3x Monitor Office 24: 447 EUR
- monitory: Monitor Office 24 za 149 EUR a Monitor Design 27 za 329 EUR
