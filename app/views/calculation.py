"""Seite „Rechenweg“: jede Zahl der Bewertung mit Herkunft, Formel und Rechnung – zum Nachrechnen."""

import pandas as pd
import streamlit as st

from app.domain.cycle import CYCLE_TRANSITION_YEARS
from app.domain.valuation import (BETA_STABLE, EXCESS_RETURN_CAP, MAX_START_GROWTH, NORMALIZATION_YEARS,
                                  ValuationError, terminal_value_without_growth)
from app.views.charts import de, signed
from app.views.state import compute, require_database


def pct(x: float | None, digits: int = 2) -> str:
    return "–" if x is None else f"{de(x * 100, digits)} %"


def mrd(x: float, digits: int = 1) -> str:
    return f"{de(x / 1e9, digits)} Mrd. $"


def esc(text: str) -> str:
    """"$" maskieren, sonst liest Markdown den Text als Formel (LaTeX)."""
    return text.replace("$", "\\$")


def table(rows: list[list], columns=("Schritt", "Formel", "Rechnung", "Ergebnis")) -> None:
    st.dataframe(pd.DataFrame(rows, columns=list(columns)), hide_index=True, width="stretch",
                 height=(len(rows) + 1) * 35 + 3)       # alle Zeilen zeigen, ohne Scrollbalken in der Tabelle


def section(number: int, title: str, what: str, why: str) -> None:
    """Überschrift mit Sprungmarke (#s1 …) und die zwei Erklärtexte."""
    st.subheader(f"{number} · {title}", anchor=f"s{number}")
    left, right = st.columns(2)
    left.markdown(f"**Was passiert hier?**  \n{esc(what)}")
    right.markdown(f"**Warum?**  \n{esc(why)}")


def remember(text: str) -> None:
    st.info(esc(f"**Merke:** {text}"))


def chain(steps: list[tuple[str, str]]) -> None:
    """Rechenkette oben: eine Kachel je Schritt, Klick springt zum Abschnitt."""
    tiles = "".join(
        f'<a href="#s{i}" style="flex:1;min-width:120px;text-decoration:none;color:inherit;border:1px solid #1B3354;'
        f'border-radius:10px;padding:8px 12px;background:#11223A">'
        f'<div style="font-size:13px;color:#8FA8C8">{i} · {name}</div>'
        f'<div style="font-size:18px;font-weight:600">{number.replace("$", "&#36;")}</div></a>'
        for i, (name, number) in enumerate(steps, 1))
    st.markdown(f'<div style="display:flex;gap:8px;flex-wrap:wrap;margin-bottom:8px">{tiles}</div>',
                unsafe_allow_html=True)


# --------------------------------------------------------------------------- Bewertung holen

st.title("Rechenweg")
require_database()
request = st.session_state.get("request")
if request is None:
    st.info("Zuerst auf der Seite **Investment-Check** ein Unternehmen und einen Stichtag wählen und **Bewerten** klicken.")
    st.stop()
try:
    collected, v = compute(request["ticker"], request["day"], request["beta"], request["ratio"])
except ValuationError as exc:
    st.error(f"Bewertung nicht möglich: {exc}")
    st.stop()

x, c, t, b, src = collected.inputs, v.computed, v.terminal, v.bridge, collected.sources
tk, fcff = v.ticker, v.path == "FCFF"
start_year = request["day"].year
files = {"IS": f"{tk}_IncomeStatement.json", "CF": f"{tk}_CashflowStatement.json", "BS": f"{tk}_BalanceSheet.json",
         "PR": f"{tk}_eod_prices.json", "RF": "RiskFreeRate (1960-2026).xlsx", "ERP": "ERP-Excel (1960-2025).xlsx",
         "ICR": "ICR_Tabellen (1999-2026).xlsx"}
period = f"Summe 4 Quartale ({src.get('base_period')})"
discount_name = "WACC" if fcff else "Eigenkapitalkosten"
discount = c["wacc"] if fcff else c["cost_of_equity"]
st.caption(f"{tk} zum {request['day']:%d.%m.%Y} · {v.path}-Pfad · jede Zahl mit Herkunft, Formel und Rechnung. "
           "Ein Klick auf eine Kachel springt zum Abschnitt.")

chain([("Rohdaten", mrd(x.revenue if fcff else x.net_income)), (discount_name, pct(discount)),
       ("Cashflow heute", mrd(c["fcff"] if fcff else c["fcfe"])), ("Wachstum", pct(c["g_start"])),
       ("10 Jahre", mrd(b["pv_cash_flows"], 0)), ("Terminal Value", mrd(b["pv_terminal"], 0)),
       ("Wert je Aktie", f"{de(v.intrinsic_value, 2)} $")])

# --------------------------------------------------------------------------- 1 Rohdaten

with st.container(border=True):
    section(1, "Rohdaten: Was wir aus den Dateien lesen",
            "Das Programm liest alle Zahlen, die die Bewertung braucht, und nimmt jeweils den letzten Stand, der am "
            "Stichtag schon bekannt war (der Quartalsbericht war bei der Börsenaufsicht SEC eingereicht). Bei "
            "Gewinn- und Cashflow-Größen sind das die letzten 4 Quartale zusammen, bei der Bilanz das letzte Quartal.",
            "Alles danach wird nur noch aus diesen Zahlen berechnet. Stimmt hier etwas nicht, ist das ganze "
            "Ergebnis falsch.")
    bd = collected.beta_detail                        # Bottom-up-Beta (Modell 2.3); leer bei manuellem Beta
    own_text = bd["own_source"] if bd else src.get("beta", "")       # eigenes Beta: Regression bzw. Profil
    own_file = (f"{files['PR']} + ^GSPC.json" if own_text.startswith("Regression") else
                files["PR"].replace("eod_prices", "Profile") if "Profil" in own_text else "–")
    if bd:
        beta_rows = [["Beta (bottom-up, verwendet)", de(x.beta, 3), "Kurse und Bilanzen der Vergleichsunternehmen",
                      src.get("beta")],
                     ["Beta der eigenen Aktie (zum Vergleich)", de(bd["own"], 3), own_file, own_text]]
    else:
        beta_rows = [["Beta", de(x.beta, 3), own_file, own_text.split(" (")[0]]]
        if "(" in own_text:                           # Standardfehler und R² der Regression in eigener Zeile
            beta_rows.append(["Beta: Güte der Schätzung", "", "", own_text[own_text.find("(") + 1:-1]])
    market = [["Letztes bekanntes Quartal", "", files["IS"], src.get("known")],
              ["Aktienkurs", f"{de(x.share_price, 2)} $", files["PR"], src.get("price")],
              ["Aktien (verwässert)", f"{de(x.diluted_shares / 1e9, 2)} Mrd.", files["IS"], "letztes Quartal"],
              *beta_rows,
              ["Risikoloser Zins", pct(x.risk_free_rate), files["RF"], src.get("risk_free_rate")],
              ["Marktrisikoprämie", pct(x.equity_risk_premium), files["ERP"], src.get("equity_risk_premium")]]
    if fcff:
        rows = [["Umsatz", mrd(x.revenue), files["IS"], period],
                ["Umsatz Vorjahr", mrd(x.revenue_prev), files["IS"], "die 4 Quartale davor"],
                ["EBIT (operatives Ergebnis)", mrd(x.ebit), files["IS"], period],
                ["Zinsaufwand", mrd(x.interest_expense), files["IS"], period],
                ["Steueraufwand", mrd(x.income_tax_expense), files["IS"], period],
                ["Gewinn vor Steuern", mrd(x.income_before_tax), files["IS"], period],
                ["Abschreibungen", mrd(x.depreciation_amortization), files["IS"], period],
                ["Investitionen (CapEx)", mrd(x.capex), files["CF"], period],
                ["Veränderung Working Capital", mrd(x.delta_working_capital), files["CF"], period],
                ["Forschung und Entwicklung (F&E)", mrd(x.rd_expense), files["IS"], period],
                ["Abschreibung kapitalisierte F&E", mrd(x.rd_amortization), files["IS"], src.get("rd")],
                ["Kapitalisierte F&E (Vorjahr)", mrd(x.rd_asset_prev), files["IS"], src.get("rd")],
                ["Nutzungsdauer F&E", f"{x.rd_life} Jahre", "Damodaran, R&DConv.xls", src.get("rd_life")],
                *([["Marketing (Verkauf und Werbung)", mrd(x.mk_expense), files["IS"], period],
                   ["Abschreibung kapitalisiertes Marketing", mrd(x.mk_amortization), files["IS"], src.get("mk")],
                   ["Kapitalisiertes Marketing (Vorjahr)", mrd(x.mk_asset_prev), files["IS"], src.get("mk")],
                   ["Nutzungsdauer Marketing", f"{x.mk_life} Jahre", "eigene Annahme",
                    "nur bei getrenntem Ausweis; der Posten enthält auch den Vertrieb"]]
                  if x.mk_expense or x.mk_asset_prev else
                  [["Marketing", "nicht getrennt", files["IS"], src.get("mk")]]),
                ["Gesetzlicher Steuersatz", pct(x.marginal_tax_rate), "feste Regel", src.get("marginal_tax_rate")],
                ["Eigenkapital (Vorjahr)", mrd(x.equity_prev), files["BS"], "Quartal ein Jahr vor dem letzten"],
                ["Schulden (Vorjahr)", mrd(x.debt_prev), files["BS"], "Quartal ein Jahr vor dem letzten"],
                ["Kasse (Vorjahr)", mrd(x.cash_prev), files["BS"], "Quartal ein Jahr vor dem letzten"],
                ["Schulden (inkl. Leasing)", mrd(x.debt), files["BS"], "letztes Quartal"],
                ["Leasingschulden (Vorjahr)", mrd(x.lease_liabilities), files["BS"], src.get("lease")],
                ["Minderheitsanteile", mrd(x.minority_interest), files["BS"], "letztes Quartal"],
                ["Vorzugsaktien", mrd(x.preferred_stock), files["BS"], "letztes Quartal"],
                ["Bargeld", mrd(x.cash), files["BS"], "letztes Quartal"],
                ["Kurzfristige Wertpapiere", mrd(x.short_term_investments), files["BS"], "letztes Quartal"],
                ["Langfristige Wertpapiere", mrd(x.long_term_investments), files["BS"], "letztes Quartal"],
                *market,
                ["Bonitätstabelle", "Zinsdeckung → Rating", files["ICR"], src.get("icr_table")],
                ["FK-Quote stabile Phase", pct(x.debt_ratio_stable), "Datenbank", src.get("debt_ratio_stable")]]
    else:
        rows = [["Jahresüberschuss", mrd(x.net_income), files["IS"], period],
                ["Jahresüberschuss Vorjahr", mrd(x.net_income_prev), files["IS"], "die 4 Quartale davor"],
                ["Eigenkapital (Vorjahr)", mrd(x.equity_prev), files["BS"], "Quartal ein Jahr vor dem letzten"],
                ["Dividenden", mrd(x.dividends_paid), files["CF"], period],
                ["Netto-Aktienrückkäufe", mrd(x.net_share_repurchases), files["CF"], "Rückkäufe − Neuemissionen"],
                *market]
    table(rows, ("Größe", "Wert", "Datei", "Zeitraum / Hinweis"))
    remember("Die ZIP-Dateien liefern die Unternehmenszahlen, die Excel-Dateien die Marktzahlen "
             "(Zins, Risikoprämie, Bonität).")

# --------------------------------------------------------------------------- 2 Kapitalkosten

if bd and not bd["financial"]:                        # Zeile „Beta bottom-up“ vor den Eigenkapitalkosten
    beta_row = [["Beta bottom-up", ("Branchen-Beta ohne Verschuldung und Kasse" if bd.get("cash_corrected")
                                    else "Branchen-Beta unverschuldet")
                 + " × (1 + (1 − Steuersatz) × Schulden ÷ Börsenwert)",
                 f"{de(bd['peer_median'], 3)} × (1 + (1 − {pct(bd['tax_rate'])}) × {pct(bd['debt_to_equity'])}); "
                 f"Median aus {bd['peers']} Unternehmen, {bd['group']}", de(x.beta, 3)]]
elif bd:
    beta_row = [["Beta bottom-up", "Median der Betas der Vergleichsgruppe (bei Banken ohne Bereinigung)",
                 f"{bd['group']}, {bd['peers']} Unternehmen", de(x.beta, 3)]]
else:
    beta_row = []

with st.container(border=True):
    if fcff:
        section(2, "Kapitalkosten: Welche Rendite erwarten die Geldgeber?",
                "Aus Zins, Beta und Risikoprämie wird berechnet, welche Rendite Aktionäre und Gläubiger erwarten. "
                "Gewichtet nach ihrem Anteil ergibt das den WACC – den Zinssatz, mit dem später alle Cashflows "
                "abgezinst werden.",
                "Geld in der Zukunft ist weniger wert als Geld heute. Wie viel weniger, bestimmt der WACC – er ist die "
                "wichtigste Stellschraube des Modells.")
        icr_text = (f"{mrd(x.ebit)} ÷ {mrd(x.interest_expense)}" if c["icr"] is not None and x.interest_expense
                    else "kein Zinsaufwand ausgewiesen")
        table([
            *beta_row,
            ["Eigenkapitalkosten", "Zins + Beta × Risikoprämie",
             f"{pct(x.risk_free_rate)} + {de(x.beta, 3)} × {pct(x.equity_risk_premium)}", pct(c["cost_of_equity"])],
            ["Zinsdeckung", "EBIT ÷ Zinsaufwand", icr_text, "–" if c["icr"] is None else de(c["icr"], 1)],
            ["Rating und Aufschlag", "aus der Bonitätstabelle",
             "höchste Stufe (Ersatzregel)" if c["icr"] is None else f"Zinsdeckung {de(c['icr'], 1)}",
             f"{c['rating']} · {pct(c['default_spread'])}"],
            ["Fremdkapitalkosten nach Steuern", "(Zins + Aufschlag) × (1 − gesetzlicher Steuersatz)",
             f"({pct(x.risk_free_rate)} + {pct(c['default_spread'])}) × (1 − {pct(c['tax_rate_stable'])})",
             pct(c["cost_of_debt"])],
            ["Anteil Eigenkapital", "Börsenwert ÷ (Börsenwert + Schulden)",
             f"{mrd(x.market_cap, 0)} ÷ ({mrd(x.market_cap, 0)} + {mrd(x.debt)})", pct(c["equity_weight"], 1)],
            ["Anteil Fremdkapital", "1 − Anteil Eigenkapital", f"1 − {pct(c['equity_weight'], 1)}",
             pct(c["debt_weight"], 1)],
            ["WACC", "Anteil EK × EK-Kosten + Anteil FK × FK-Kosten",
             f"{pct(c['equity_weight'], 1)} × {pct(c['cost_of_equity'])} + {pct(c['debt_weight'], 1)} × "
             f"{pct(c['cost_of_debt'])}", pct(c["wacc"])],
        ])
        remember(f"Der Börsenwert ist Kurs × Aktien = {de(x.share_price, 2)} $ × {de(x.diluted_shares / 1e9, 2)} Mrd. "
                 f"= {mrd(x.market_cap, 0)}. Je weniger Schulden, desto näher liegt der WACC an den "
                 "Eigenkapitalkosten.")
    else:
        dividend = v.company_type == "Dividend"          # Modell 2.7.0: REITs und regulierte Versorger
        section(2, "Eigenkapitalkosten: Welche Rendite erwarten die Aktionäre?",
                ("Bei REITs und Versorgern wird nur mit den Eigenkapitalkosten gerechnet: Zins plus Beta mal "
                 "Risikoprämie (CAPM)." if dividend else
                 "Bei Banken und Versicherungen wird nur mit den Eigenkapitalkosten gerechnet: Zins plus Beta mal "
                 "Risikoprämie (CAPM)."),
                ("REITs und Versorger investieren dauerhaft mehr, als sie verdienen, und finanzieren das über Schulden. "
                 "Darum wird direkt der Cashflow an die Aktionäre (Dividenden) bewertet und mit deren "
                 "Renditeerwartung abgezinst." if dividend else
                 "Bei Finanzunternehmen sind Schulden Teil des Geschäfts (Einlagen, Kredite). Darum wird direkt der "
                 "Cashflow an die Aktionäre bewertet und mit deren Renditeerwartung abgezinst."))
        table([*beta_row, ["Eigenkapitalkosten", "Zins + Beta × Risikoprämie",
                f"{pct(x.risk_free_rate)} + {de(x.beta, 3)} × {pct(x.equity_risk_premium)}",
                pct(c["cost_of_equity"])]])
        remember("Die Eigenkapitalkosten sind hier der Zinssatz, mit dem alle Cashflows abgezinst werden.")

# --------------------------------------------------------------------------- 3 Cashflow heute

# Bezeichnung der kapitalisierten Posten: Forschung, seit Modell 2.8.0 bei getrennt ausgewiesenem Marketing auch dieses
inv_name = ("Forschung und Marketing" if c.get("rd_net") and c.get("mk_net") else
            "Marketing" if c.get("mk_net") else "Forschung")

with st.container(border=True):
    if fcff:
        section(3, "Free Cashflow heute: Wie viel Geld bleibt frei?",
                "Vom operativen Ergebnis werden die Steuern abgezogen, dann das, was wieder investiert werden muss. "
                "Übrig bleibt der Free Cashflow to Firm (FCFF).",
                "Der FCFF ist der Ausgangspunkt der Bewertung: Ein Unternehmen ist so viel wert, wie es in Zukunft an "
                "freiem Geld erwirtschaftet.")
        rows = [
            (["Steuersatz", "Verlustjahr: keine Steuer (Modell 2.5, Damodaran)",
              f"Gewinn vor Steuern {mrd(x.income_before_tax)} <= 0", pct(c["tax_rate"])]
             if x.income_before_tax <= 0 else
             ["Steuersatz", "Steueraufwand ÷ Gewinn vor Steuern",
              f"{mrd(x.income_tax_expense)} ÷ {mrd(x.income_before_tax)}", pct(c["tax_rate"])]),
            *([["Zinsanteil Leasing", "Leasingschulden (Vorjahr) × Fremdkapitalzins vor Steuern",
                f"{mrd(x.lease_liabilities)} × {pct(c['lease_rate'])}", mrd(c["lease_interest"])],
               ["EBIT inkl. Leasing", "EBIT + Zinsanteil Leasing", f"{mrd(x.ebit)} + {mrd(c['lease_interest'])}",
                mrd(c["ebit_adjusted"])]] if c.get("lease_interest") else []),
            ["EBIT nach Steuern", "EBIT × (1 − Steuersatz)",
             f"{mrd(c.get('ebit_adjusted', x.ebit))} × (1 − {pct(c['tax_rate'])})", mrd(c["after_tax_ebit"])],
            ["Netto-Reinvestition", "CapEx − Abschreibungen + ΔWorking Capital",
             f"{mrd(x.capex)} − {mrd(x.depreciation_amortization)} + ({mrd(x.delta_working_capital)})",
             mrd(c["reinvestment"])],
            ["FCFF", "EBIT nach Steuern − Netto-Reinvestition",
             f"{mrd(c['after_tax_ebit'])} − ({mrd(c['reinvestment'])})", mrd(c["fcff"])],
        ]
        if c["rd_net"] or c["mk_net"]:  # Forschung (und Marketing) als Investition: ändert Gewinn und Reinvestition
            if c["rd_net"]:
                rows.append(["Forschung: Netto-Investition", "F&E-Aufwand − Abschreibung der kapitalisierten F&E",
                             f"{mrd(x.rd_expense)} − {mrd(x.rd_amortization)}", mrd(c["rd_net"])])
            if c["mk_net"]:
                rows.append(["Marketing: Netto-Investition", "Marketingaufwand − Abschreibung des kapitalisierten Marketings",
                             f"{mrd(x.mk_expense)} − {mrd(x.mk_amortization)}", mrd(c["mk_net"])])
            rows += [
                [f"EBIT nach Steuern inkl. {inv_name}", f"EBIT nach Steuern + Netto-Investition {inv_name}",
                 f"{mrd(c['after_tax_ebit'])} + {mrd(c['intangible_net'])}", mrd(c["after_tax_ebit_adjusted"])],
                [f"Reinvestition inkl. {inv_name}", f"Netto-Reinvestition + Netto-Investition {inv_name}",
                 f"{mrd(c['reinvestment'])} + {mrd(c['intangible_net'])}", mrd(c["reinvestment_adjusted"])],
            ]
        table(rows)
        remember(f"{inv_name} wird wie eine Investition behandelt und über {x.rd_life if c['rd_net'] else x.mk_life} Jahre "
                 "abgeschrieben" + (" (Forschung nach Branche, Damodaran; Marketing: eigene Annahme von "
                                    f"{x.mk_life} Jahren, nur wo getrennt ausgewiesen)" if c["rd_net"] and c["mk_net"] else
                                    " (Branche, nach Damodaran)" if c["rd_net"] else " (eigene Annahme)")
                 + ". Gewinn "
                 "und Reinvestition steigen dadurch um denselben Betrag – der FCFF bleibt gleich, aber Wachstum und "
                 "Kapitalrendite werden richtig gemessen." if c["intangible_net"] else
                 "Ist die Netto-Reinvestition negativ, wurde weniger investiert als abgeschrieben – das erhöht den FCFF."
                 if c["reinvestment"] < 0 else
                 "Je mehr reinvestiert wird, desto weniger bleibt heute frei – dafür wächst das Unternehmen.")
    else:
        section(3, "Free Cashflow heute: Was fließt an die Aktionäre?",
                "Der Free Cashflow to Equity (FCFE) ist das, was tatsächlich an die Aktionäre fließt: Dividenden plus "
                "Netto-Aktienrückkäufe. Der Rest des Gewinns bleibt im Unternehmen.",
                "Der FCFE ist der Ausgangspunkt der Bewertung – der Wert einer Aktie ergibt sich aus dem Geld, das "
                "künftig an die Aktionäre fließt.")
        table([
            ["Ausschüttung", "Dividenden + Netto-Rückkäufe",
             f"{mrd(x.dividends_paid)} + {mrd(x.net_share_repurchases)}", mrd(c["shareholder_payout"])],
            ["Eigenkapital-Reinvestition", "Jahresüberschuss − Ausschüttung",
             f"{mrd(x.net_income)} − {mrd(c['shareholder_payout'])}", mrd(c["equity_reinvestment"])],
            ["FCFE", "Jahresüberschuss − Eigenkapital-Reinvestition",
             f"{mrd(x.net_income)} − {mrd(c['equity_reinvestment'])}", mrd(c["fcfe"])],
        ])
        remember("Der FCFE ist hier gleich der Ausschüttung an die Aktionäre.")

# --------------------------------------------------------------------------- 4 Wachstum

with st.container(border=True):
    normalized = c["normalized_years"] > 0
    cyclical = fcff and c.get("cycle_margin") is not None             # Modell 2.5: Mediane über den Zyklus
    past = (x.past_years or [])[:c["normalized_years"] or NORMALIZATION_YEARS]   # zyklisch: 10 Jahre
    section(4, "Wachstum: Wie schnell wächst das Unternehmen?",
            ("Das Modell schätzt das Wachstum aus den Fundamentaldaten: Wer viel und rentabel reinvestiert, wächst. "
             f"Damit ein einzelnes Ausnahmejahr nicht alles bestimmt, werden Reinvestitionsquote und Rendite über "
             f"{len(past)} Jahre gemittelt (normalisiertes Basisjahr nach Damodaran)"
             + (", bei zyklischen Unternehmen als Median über den ganzen Zyklus." if cyclical else ".")) if normalized else
            ("Das Modell schätzt das Wachstum zuerst aus den Fundamentaldaten: Wer viel und rentabel reinvestiert, "
             "wächst. Ist dieser Wert nicht positiv, nimmt es das Wachstum des letzten Jahres."),
            "Das Wachstum bestimmt, wie sich der Cashflow in den nächsten 10 Jahren entwickelt. Langfristig darf es "
            "nicht über dem risikolosen Zins liegen."
            + (" Bei diesem Unternehmen gilt die Umsatzmethode (Damodaran): Der Umsatz wächst mit der Rate der "
               "letzten Jahre (kleineres Wachstum aus 3 und 5 Jahren, höchstens 30 %) fünf Jahre lang, die Marge nähert "
               "sich der Branche, die Reinvestition folgt dem Umsatzzuwachs." if c.get("growth_model") else ""))
    used_fundamental = c["g_source"].startswith("fundamental")
    mark = lambda used: "✓ verwendet" if used else "nicht verwendet"
    earnings_name = f"EBIT n. St. inkl. {inv_name}" if fcff else "Jahresüberschuss"
    capital_name = "Investiertes Kapital (Vorjahr)" if fcff else "Eigenkapital (Vorjahr)"
    return_name = "Kapitalrendite" if fcff else "Eigenkapitalrendite"
    if normalized:                                   # die Jahre, aus denen der Durchschnitt gebildet wird
        sums = [sum(y.earnings for y in past), sum(y.reinvestment for y in past), sum(y.capital for y in past)]
        total = (["Median (zyklisch)", "", "", "", pct(c["roc"], 1), pct(c["reinvestment_rate"], 1)] if cyclical else
                 ["Summe", mrd(sums[0]), mrd(sums[1]), mrd(sums[2]), pct(sums[0] / sums[2], 1),
                  pct(sums[1] / sums[0], 1)])
        table([[y.label, mrd(y.earnings), mrd(y.reinvestment), mrd(y.capital),
                pct(y.earnings / y.capital, 1) if y.capital > 0 else "–",
                pct(y.reinvestment / y.earnings, 1) if y.earnings > 0 else "–"] for y in past] + [total],
              ("Jahr (4 Quartale)", earnings_name, "Reinvestition", capital_name, return_name, "Reinvestitionsquote"))
    if fcff:
        # Modell 2.2: stabile Rendite am WACC der stabilen Phase begrenzt (Berechnung in Abschnitt 6)
        cap_name, cap_rate = (("WACC stabil (Abschnitt 6)", c["wacc_stable"]) if x.roc_cap_on_stable_wacc
                              else ("WACC", c["wacc"]))
        rows = [
            ["Investiertes Kapital",
             "Eigenkapital + Schulden − Kasse + kapitalisierte F&E" + (" + kapitalisiertes Marketing" if x.mk_asset_prev else "")
             + " (Vorjahr)",
             f"{mrd(x.equity_prev)} + {mrd(x.debt_prev)} − {mrd(x.cash_prev)} + {mrd(x.rd_asset_prev)}"
             + (f" + {mrd(x.mk_asset_prev)}" if x.mk_asset_prev else ""),
             mrd(c["invested_capital"])],
            ["Kapitalrendite (ROC) im Basisjahr", f"EBIT nach Steuern inkl. {inv_name} ÷ investiertes Kapital",
             f"{mrd(c['after_tax_ebit_adjusted'])} ÷ {mrd(c['invested_capital'])}", pct(c["roc_base"], 1)],
            ["Reinvestitionsquote im Basisjahr", f"Reinvestition inkl. {inv_name} ÷ EBIT nach Steuern inkl. {inv_name}",
             f"{mrd(c['reinvestment_adjusted'])} ÷ {mrd(c['after_tax_ebit_adjusted'])}",
             pct(c["reinvestment_rate_base"], 1)],
        ]
        if normalized:
            rows += ([
                ["Kapitalrendite (ROC) normalisiert", "zyklisch: Median der Jahresrenditen (Tabelle oben)",
                 f"Median über {len(past)} Jahre", pct(c["roc"], 1)],
                ["Reinvestitionsquote normalisiert", "zyklisch: Median der Jahresquoten, nur Gewinnjahre",
                 f"Median über {len(past)} Jahre", pct(c["reinvestment_rate"], 1)],
            ] if cyclical else [
                ["Kapitalrendite (ROC) normalisiert", "Summe Gewinn ÷ Summe Kapital",
                 f"{mrd(sums[0])} ÷ {mrd(sums[2])}", pct(c["roc"], 1)],
                ["Reinvestitionsquote normalisiert", "Summe Reinvestition ÷ Summe Gewinn",
                 f"{mrd(sums[1])} ÷ {mrd(sums[0])}", pct(c["reinvestment_rate"], 1)],
            ])
        rows += [
            ["Fundamentales Wachstum", "ROC × Reinvestitionsquote",
             f"{pct(c['roc'], 1)} × {pct(c['reinvestment_rate'], 1)}",
             f"{pct(c['g_fundamental'])} · {mark(used_fundamental)}"],
            ["Historisches Wachstum", "Umsatz ÷ Umsatz Vorjahr − 1", f"{mrd(x.revenue)} ÷ {mrd(x.revenue_prev)} − 1",
             f"{pct(c['g_historical'])} · {mark(not used_fundamental and not c.get('growth_model'))}"],
            *([["Umsatzwachstum nachhaltig (Umsatzmethode)", "kleineres Wachstum p. a. über 3 und über 5 Jahre",
                f"{pct(c['revenue_cagr'])}; Zielmarge der Branche {pct(c['target_margin'])}, "
                f"Umsatz ÷ Kapital {de(c['growth_sales_to_capital'], 2)}", "✓ verwendet"],
               ["Startwachstum (verwendet)", "höchstens 30 % (Umsatzmethode)",
                f"min({pct(c['revenue_cagr'])}; 30 %)", pct(c["g_start"])]] if c.get("growth_model") else
              [["Startwachstum (verwendet)", f"höchstens {de(MAX_START_GROWTH * 100)} % (Sicherheitsnetz)",
                f"min(gewähltes Wachstum; {de(MAX_START_GROWTH * 100)} %)", pct(c["g_start"])]]),
            (["Dauerwachstum (stabile Phase)", "risikoloser Zins (Damodaran, Modell 2.8.0)",
              f"{pct(x.risk_free_rate)}", pct(c["g_stable"])] if x.stable_growth_is_rf else
             ["Dauerwachstum (stabile Phase)", "kleiner Wert von: risikoloser Zins, Startwachstum (mindestens 0 %)",
              f"min({pct(x.risk_free_rate)}; {pct(c['g_start'])})", pct(c["g_stable"])]),
            ["Kapitalrendite stabil",
             f"höchstens {cap_name} + {de(EXCESS_RETURN_CAP * 100)} %-Punkte, mindestens WACC stabil (Damodaran)",
             f"max(min({pct(c['roc'], 1)}; {pct(cap_rate)} + {de(EXCESS_RETURN_CAP * 100)} %); "
             f"{pct(c['wacc_stable'])})", pct(c["roc_stable"], 1)],
            ["Reinvestitionsquote stabil", "Dauerwachstum ÷ Kapitalrendite stabil",
             f"{pct(c['g_stable'])} ÷ {pct(c['roc_stable'], 1)}", pct(c["reinvestment_rate_stable"], 1)],
        ]
    else:
        rows = [
            ["Eigenkapitalrendite (ROE) im Basisjahr", "Jahresüberschuss ÷ Eigenkapital Vorjahr",
             f"{mrd(x.net_income)} ÷ {mrd(x.equity_prev)}", pct(c["roe_base"], 1)],
            ["Reinvestitionsquote im Basisjahr", "EK-Reinvestition ÷ Jahresüberschuss",
             f"{mrd(c['equity_reinvestment'])} ÷ {mrd(x.net_income)}", pct(c["equity_reinvestment_rate_base"], 1)],
        ]
        if normalized:
            rows += [
                ["Eigenkapitalrendite (ROE) normalisiert", "Summe Gewinn ÷ Summe Eigenkapital",
                 f"{mrd(sums[0])} ÷ {mrd(sums[2])}", pct(c["roe"], 1)],
                ["Reinvestitionsquote normalisiert", "Summe einbehaltener Gewinn ÷ Summe Gewinn",
                 f"{mrd(sums[1])} ÷ {mrd(sums[0])}", pct(c["equity_reinvestment_rate"], 1)],
            ]
        rows += [
            ["Fundamentales Wachstum", "ROE × Reinvestitionsquote",
             f"{pct(c['roe'], 1)} × {pct(c['equity_reinvestment_rate'], 1)}",
             f"{pct(c['g_fundamental'])} · {mark(used_fundamental)}"],
            ["Historisches Wachstum", "Jahresüberschuss ÷ Vorjahr − 1",
             f"{mrd(x.net_income)} ÷ {mrd(x.net_income_prev)} − 1",
             f"{pct(c['g_historical'])} · {mark(not used_fundamental)}"],
            ["Startwachstum (verwendet)", f"höchstens {de(MAX_START_GROWTH * 100)} % (Sicherheitsnetz)",
             f"min(gewähltes Wachstum; {de(MAX_START_GROWTH * 100)} %)", pct(c["g_start"])],
            (["Dauerwachstum (stabile Phase)", "risikoloser Zins (Damodaran, Modell 2.8.0)",
              f"{pct(x.risk_free_rate)}", pct(c["g_stable"])] if x.stable_growth_is_rf else
             ["Dauerwachstum (stabile Phase)", "kleiner Wert von: risikoloser Zins, Startwachstum (mindestens 0 %)",
              f"min({pct(x.risk_free_rate)}; {pct(c['g_start'])})", pct(c["g_stable"])]),
            ["Eigenkapitalrendite stabil", f"höchstens EK-Kosten stabil + {de(EXCESS_RETURN_CAP * 100)} %-Punkte, "
             "mindestens EK-Kosten stabil (Damodaran)",
             f"max(min({pct(c['roe'], 1)}; {pct(c['cost_of_equity_stable'])} + {de(EXCESS_RETURN_CAP * 100)} %); "
             f"{pct(c['cost_of_equity_stable'])})", pct(c["roe_stable"], 1)],
            ["Reinvestitionsquote stabil", "Dauerwachstum ÷ Eigenkapitalrendite stabil",
             f"{pct(c['g_stable'])} ÷ {pct(c['roe_stable'], 1)}", pct(c["equity_reinvestment_rate_stable"], 1)],
        ]
    table(rows)
    remember(f"Startwachstum {pct(c['g_start'])} ({c['g_source']}), langfristig {pct(c['g_stable'])}. "
             "Dazwischen läuft das Wachstum in 10 gleich großen Schritten.")

# --------------------------------------------------------------------------- 5 Projektion

with st.container(border=True):
    base_name = "Umsatz" if fcff else "Jahresüberschuss"
    cyclical = fcff and c.get("cycle_margin") is not None             # Modell 2.5: Marge läuft auf den Zyklus-Median
    margin_text = (f"{pct(c['ebit_margin'], 1)} → {pct(c['cycle_margin'], 1)} in {CYCLE_TRANSITION_YEARS} Jahren"
                   if cyclical else pct(c.get("ebit_margin") or 0, 1))
    section(5, "Die nächsten 10 Jahre: Projektion und Abzinsung",
            f"Für jedes Jahr wird der {base_name} mit dem Wachstum fortgeschrieben und daraus der Free Cashflow "
            f"berechnet" + (f" (Umsatz × EBIT-Marge {margin_text} × (1 − Steuersatz), plus "
                            f"Netto-Investition {inv_name}, × (1 − Reinvestitionsquote)). Der Steuersatz läuft dabei "
                            f"vom tatsächlichen ({pct(c['tax_rate'], 1)}) zum gesetzlichen Satz "
                            f"({pct(c['tax_rate_stable'], 1)})" if fcff else
                            " (Jahresüberschuss × (1 − Reinvestitionsquote))")
            + f". Dann wird er mit dem {discount_name} auf heute abgezinst"
            + (f"; ab Jahr 6 gleitet der {discount_name} in fünf gleichen Schritten auf den der stabilen Phase "
               "(Damodaran, Modell 2.8.0)." if x.glide_cost_of_capital else "."),
            "Es gibt keine Prognosedaten – jedes Jahr ist eine Fortschreibung aus dem Basisjahr. Der Abzinsfaktor "
            "zeigt, wie stark ein Dollar aus diesem Jahr heute „schrumpft“.")
    tax = lambda p: [pct(p.tax_rate, 1)] if fcff else []          # Steuersatz-Spalte nur im FCFF-Pfad
    glide = x.glide_cost_of_capital
    previous_factor = [1.0]
    def yearly_rate(p) -> list[str]:                              # Kapitalkosten des Jahres = Faktor ÷ Faktor des Vorjahres − 1
        rate = p.discount_factor / previous_factor[0] - 1
        previous_factor[0] = p.discount_factor
        return [pct(rate, 2)] if glide else []
    rows = [[str(start_year + p.year), pct(p.growth), mrd(p.base), *tax(p), pct(p.reinvestment_rate, 1),
             mrd(p.cash_flow), *yearly_rate(p), de(p.discount_factor, 3), mrd(p.present_value)] for p in v.projection]
    rows.append(["Summe", "", "", *([""] if fcff else []), "", mrd(sum(p.cash_flow for p in v.projection)),
                 *([""] if glide else []), "", mrd(b["pv_cash_flows"])])
    table(rows, ("Jahr", "Wachstum", base_name, *(["Steuersatz"] if fcff else []), "Reinv.-Quote", "Free Cashflow",
                 *([discount_name + " im Jahr"] if glide else []),
                 "Abzinsfaktor (kumuliert)" if glide else f"Abzinsfaktor (1 + {discount_name})ⁿ", "Wert heute"))
    p1 = v.projection[0]
    if cyclical:
        st.caption(esc(f"Normalisierte Marge: {src.get('cycle')}. Die heutige Marge spiegelt einen Boom, eine Krise "
                       f"oder einen vorübergehenden Verlust, deshalb läuft sie in {CYCLE_TRANSITION_YEARS} Jahren auf "
                       "den Median über einen ganzen Zyklus; danach und im Terminal Value gilt der Median "
                       "(Damodaran, Modell 2.5)."))
    remember(f"Wert heute = Free Cashflow ÷ Abzinsfaktor. Beispiel {start_year + 1}: {mrd(p1.cash_flow)} ÷ "
             f"{de(p1.discount_factor, 3)} = {mrd(p1.present_value)}.")

# --------------------------------------------------------------------------- 6 Terminal Value

with st.container(border=True):
    section(6, f"Terminal Value: Der Wert ab {start_year + 11}",
            "Nach 10 Jahren nimmt das Modell an, dass das Unternehmen für immer gleichmäßig wächst. Alle Cashflows "
            "ab dann werden mit einer Formel zu einem Wert zusammengefasst und auf heute abgezinst.",
            f"Ohne Terminal Value würde das Modell so tun, als ob das Unternehmen nach {start_year + 10} aufhört zu "
            "existieren.")
    df10 = v.projection[-1].discount_factor
    no_growth = terminal_value_without_growth(v)
    rows = [["Eigenkapitalkosten stabil", f"Zins + {de(BETA_STABLE, 1)} × Risikoprämie",
             f"{pct(x.risk_free_rate)} + {de(BETA_STABLE, 1)} × {pct(x.equity_risk_premium)}",
             pct(c["cost_of_equity_stable"])]]
    if fcff:
        rows.append(["WACC stabil", "mit der FK-Quote der Branche",
                     f"{pct(1 - x.debt_ratio_stable, 1)} × {pct(c['cost_of_equity_stable'])} + "
                     f"{pct(x.debt_ratio_stable, 1)} × {pct(c['cost_of_debt'])}", pct(c["wacc_stable"])])
    rows += [
        [f"Cashflow {start_year + 11}", "Jahr 10 fortgeschrieben, mit stabiler Reinvestitionsquote", "",
         mrd(t["cash_flow_next"])],
        ["Terminal Value", "Cashflow ÷ (Kapitalkosten stabil − Dauerwachstum)",
         f"{mrd(t['cash_flow_next'])} ÷ ({pct(t['discount_rate'])} − {pct(t['growth'])})", mrd(t["terminal_value"])],
        ["Wert heute", "Terminal Value ÷ Abzinsfaktor Jahr 10", f"{mrd(t['terminal_value'])} ÷ {de(df10, 3)}",
         mrd(t["present_value"])],
        ["davon: ohne Wachstum",
         ("EBIT n. St." if fcff else "Jahresüberschuss") + " Jahr 10 ÷ Kapitalkosten stabil ÷ Abzinsfaktor",
         f"… ÷ {pct(t['discount_rate'])} ÷ {de(df10, 3)}", mrd(no_growth)],
        ["davon: durch Dauerwachstum", "Wert heute − ohne Wachstum",
         f"{mrd(t['present_value'])} − {mrd(no_growth)}", mrd(t["present_value"] - no_growth)],
    ]
    table(rows)
    share = t["share_of_value"]
    remember((f"{pct(share, 0)} des Unternehmenswerts kommen aus dem Terminal Value – deshalb sind "
              "Dauerwachstum und Kapitalkosten der stabilen Phase so wichtig. " if share is not None else
              "Der Unternehmenswert ist nicht positiv, einen Anteil des Terminal Values gibt es nicht. ") +
             "„Ohne Wachstum“ braucht keine "
             "Reinvestition; ist die Kapitalrendite stabil kleiner als die Kapitalkosten, wird der Wachstumsanteil "
             "negativ – Wachstum vernichtet dann Wert.")

# --------------------------------------------------------------------------- 7 Wert je Aktie

with st.container(border=True):
    section(7, "Vom Unternehmenswert zum Wert je Aktie",
            ("Die Werte aus Schritt 5 und 6 ergeben den Wert des operativen Geschäfts. Kasse und Wertpapiere kommen "
             "dazu, Schulden werden abgezogen. Der Rest gehört den Aktionären und wird durch die Anzahl der Aktien "
             "geteilt.") if fcff else
            ("Beim FCFE-Pfad ergeben die Werte aus Schritt 5 und 6 direkt den Wert für die Aktionäre. Er wird durch "
             "die Anzahl der Aktien geteilt."),
            "So wird aus einer Milliardensumme eine Zahl, die man direkt mit dem Börsenkurs vergleichen kann.")
    rows = [["Wert der 10 Jahre", "aus Schritt 5", mrd(b["pv_cash_flows"])],
            ["+ Terminal Value", "aus Schritt 6", mrd(b["pv_terminal"])]]
    if fcff:
        rows += [["= Unternehmenswert", "", mrd(b["enterprise_value"])],
                 ["+ Kasse & Wertpapiere", f"{mrd(x.cash)} + {mrd(x.short_term_investments)} + "
                                           f"{mrd(x.long_term_investments)}", mrd(b["non_operating_assets"])],
                 ["− Schulden", "aus der Bilanz, inkl. Leasing", mrd(-b["debt"])]]
        if b.get("minority_interest"):
            rows.append(["− Minderheitsanteile", "Anteile anderer Eigentümer an Tochterfirmen",
                         mrd(-b["minority_interest"])])
        if b.get("preferred_stock"):
            rows.append(["− Vorzugsaktien", "gehören nicht den Stammaktionären", mrd(-b["preferred_stock"])])
    rows += [["= Eigenkapitalwert", "", mrd(b["equity_value"])],
             ["÷ Aktien", f"{de(b['diluted_shares'] / 1e9, 2)} Mrd. Aktien", f"{de(v.intrinsic_value, 2)} $ je Aktie"],
             ["Abweichung vom Kurs", f"({de(v.intrinsic_value, 2)} − {de(v.market_price, 2)}) ÷ {de(v.market_price, 2)} "
                                     f"({src.get('price')})", signed(v.difference_percent)]]
    table(rows, ("Schritt", "Rechnung", "Ergebnis"))
    remember(f"Fairer Wert {de(v.intrinsic_value, 2)} $ gegenüber Kurs {de(v.market_price, 2)} $ – "
             f"Einstufung: {v.investment_signal}.")