# Úkol č. 2 – AI produktový asistent (n8n + PostgreSQL)

## Co bylo vytvořeno

Lokálně běžící AI asistent v n8n, který odpovídá na dotazy o elektronice podle dat z PostgreSQL. Pro práci s katalogem používá **Postgres Tool**, nikoliv údaje vymyšlené jazykovým modelem.

## Architektura

```text
Uživatel (chat)
   ↓
When chat message received
   ↓
AI Agent
   ├── OpenAI Chat Model (při testu gpt-4.1-mini)
   └── Postgres Tool (Execute Query)
                  ↓
            PostgreSQL → skola.ukol2_demo.products
```

- **Orchestrace:** n8n spuštěné lokálně v Podman kontejneru
- **Databáze:** PostgreSQL 16, databáze `skola`, schéma `ukol2_demo`, tabulka `products`
- **Vstup:** zpráva v n8n chatu
- **Nástroj:** SQL dotaz pro získání katalogu produktů
- **Výstup:** odpověď v přirozeném jazyce, výchozí jazyk slovenština

## Dotaz používaný nástrojem

```sql
SELECT sku, name, category, price_eur, stock_quantity
FROM ukol2_demo.products
ORDER BY name;
```

Dotaz ponecháváme v režimu **Fixed**. Neprovádí zápis ani změnu databázových záznamů. Nástroj vrací všechny produkty a agent z nich odvozuje odpověď.

## Pravidla asistenta

- Pro otázky o produktech, cenách a dostupnosti použít databázový nástroj.
- Nevymýšlet produkty, ceny ani skladové zásoby.
- Produkt je skladem, pouze pokud `stock_quantity > 0`.
- Ceny jsou v EUR.
- Odpovídat slovensky, pokud uživatel nepožádá o jiný jazyk.

## Ověřené scénáře

| Otázka | Očekávaný a při testu potvrzený výsledek |
|---|---|
| Které produkty nejsou skladem? | Notebook Travel 13 a USB-C Hub |
| Jaký je nejlevnější notebook skladem? | Notebook Study 14 za 599 EUR |
| Jaké monitory jsou dostupné? | Monitor Office 24 za 149 EUR (12 ks), Monitor Design 27 za 329 EUR (4 ks) |

Celkem bylo v tabulce při testování **10 produktů** a všechny tři kontrolní dotazy agent zodpověděl správně.

## Reprodukce projektu

1. Spusťte PostgreSQL a n8n (například přes Podman); oba kontejnery musí mít společnou síť.
2. V databázi `skola` připravte katalog ze souboru `database/seed.sql` (na **nové, prázdné databázi**).
3. Importujte do n8n exportovaný workflow JSON (viz níže).
4. V n8n nastavte **OpenAI credentials** pomocí vlastního API klíče.
5. V **Postgres credentials** nastavte host podle prostředí (v našem Podman prostředí `skola-postgres`), port `5432`, databázi `skola` a odpovídající přihlašovací údaje.
6. Otevřete n8n chat a spusťte testovací otázky výše.

**API klíče a databázová hesla nepatří na GitHub ani do exportu.** Po importu je nutné připojit vlastní credentials.

## Soubor workflow

Export aktuálního workflow z n8n se uloží do tohoto adresáře jako `skola-ai-product-agent.json`. Soubor je potřeba získat přímo z lokálního n8n (**Workflow menu → Download/Export**), aby odpovídal skutečně otestovanému řešení.

> Stav: Implementace a testování fungují. Výsledný workflow JSON je třeba ještě exportovat a nahrát do repozitáře.
