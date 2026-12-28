"""Dashboard Streamlit de suivi des KPIs du pipeline CheckItAI.

Lancement (depuis la racine du projet) :
    uv run streamlit run src/dashboard/app.py

Le dashboard lit les rapports 'rapport_run_*.json' produits par les pipelines
d'extraction, de transformation et de chargement (voir rapports.py).
Trois onglets : derniers runs (encadres KPI), historique (graphiques +
tableau) et aide (lecture des indicateurs pour un public non technique).
Un rafraichissement automatique optionnel relit les rapports toutes les
X secondes (st.fragment run_every) pour detecter les nouveaux runs.
"""

import sys
from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st

# racine du projet sur sys.path (streamlit n'ajoute que le dossier du script)
PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.dashboard.rapports import DEFAULT_DATA_DIR, load_rapports  # noqa: E402

ETAPE_LABELS = {
    "extract": "Extraction",
    "transform": "Transformation",
    "load": "Chargement (load)",
}

# ---------------------------------------------------------------------------
# Helpers d'affichage
# ---------------------------------------------------------------------------


def _fmt_int(value) -> str:
    """Formate un entier pour l'affichage ('n/d' si absent)."""
    if value is None or pd.isna(value):
        return "n/d"
    return f"{int(value):,}".replace(",", " ")


def _fmt_duree(value) -> str:
    """Formate une durée en secondes ('n/d' si absente, ex. anciens rapports)."""
    if value is None or pd.isna(value):
        return "n/d"
    return f"{value:.1f} s"


def _fmt_pct(part, total) -> str:
    """Formate un pourcentage part/total ('n/d' si non calculable)."""
    if part is None or total is None or pd.isna(part) or pd.isna(total) or total == 0:
        return "n/d"
    return f"{100 * part / total:.0f} %"


def _delta(latest: pd.Series, previous: pd.Series | None, col: str):
    """Delta entre le dernier run et le précédent sur une colonne (None si non calculable)."""
    if previous is None or pd.isna(latest.get(col)) or pd.isna(previous.get(col)):
        return None
    return int(latest[col] - previous[col])


def _metrics_grid(items: list[tuple], cols_per_row: int = 4) -> None:
    """Affiche des st.metric en grille.

    items : liste de (label, valeur, delta, delta_color) ; delta et delta_color
    peuvent être None.
    """
    for i in range(0, len(items), cols_per_row):
        cols = st.columns(cols_per_row)
        for col, item in zip(cols, items[i:i + cols_per_row]):
            label, valeur, delta, delta_color = item
            col.metric(label, valeur, delta=delta, delta_color=delta_color)


def _dernier_et_precedent(df: pd.DataFrame, etape: str, source: str | None = None):
    """Retourne (dernier run, run précédent) pour une étape (et source optionnelle)."""
    sub = df[(df["etape"] == etape) & df["date"].notna()]
    if source is not None:
        sub = sub[sub["source"] == source]
    sub = sub.sort_values("date")
    if sub.empty:
        return None, None
    latest = sub.iloc[-1]
    previous = sub.iloc[-2] if len(sub) > 1 else None
    return latest, previous


def _entete_run(latest: pd.Series) -> str:
    """Ligne d'en-tête d'un encadré : date du run en heure lisible."""
    return f"Run du {latest['date']:%d/%m/%Y à %H:%M} UTC"


# Formats de date europeens (24 h) pour les graphiques : les st.line_chart natifs
# formatent l'axe temporel en AM/PM (locale Vega-Lite par defaut) sans option de
# changement ; on passe par Altair (fourni avec Streamlit) pour fixer le format.
FORMAT_DATE_AXE = "%d/%m %H:%M"
FORMAT_DATE_TOOLTIP = "%d/%m/%Y %H:%M"


def _graphique_temporel(df: pd.DataFrame, y: str, couleur: str, titre_y: str) -> alt.Chart:
    """Graphique en lignes temporelles avec axe des dates au format europeen (24 h)."""
    # Altair n'accepte pas les datetime avec fuseau horaire : conversion en UTC naive
    data = df.copy()
    data["date"] = data["date"].dt.tz_convert("UTC").dt.tz_localize(None)
    return (
        alt.Chart(data)
        .mark_line(point=True)
        .encode(
            x=alt.X("date:T", title="Date (UTC)",
                    axis=alt.Axis(format=FORMAT_DATE_AXE, labelAngle=-45)),
            y=alt.Y(y, title=titre_y),
            color=alt.Color(couleur, title=None),
            tooltip=[
                alt.Tooltip("date:T", title="Date (UTC)", format=FORMAT_DATE_TOOLTIP),
                alt.Tooltip(couleur, title="Série"),
                alt.Tooltip(y, title=titre_y),
            ],
        )
        .properties(height=300)
    )


# ---------------------------------------------------------------------------
# Onglet 1 : derniers runs
# ---------------------------------------------------------------------------


def _vue_derniers_runs(df: pd.DataFrame) -> None:
    st.subheader("Extraction — collecte des articles")
    sources = sorted(df.loc[df["etape"] == "extract", "source"].unique())
    if not sources:
        st.info("Aucun rapport d'extraction disponible.")
    for source in sources:
        latest, previous = _dernier_et_precedent(df, "extract", source)
        if latest is None:
            continue
        with st.container(border=True):
            st.markdown(f"**{source}** — {_entete_run(latest)}")
            items = [
                ("Articles collectés", _fmt_int(latest["articles_produits"]),
                 _delta(latest, previous, "articles_produits"), "normal"),
                ("Images téléchargées",
                 f"{_fmt_int(latest['images_telechargees'])} / {_fmt_int(latest['images_avec_url'])}",
                 None, "off"),
                ("Taux de réussite images",
                 _fmt_pct(latest["images_telechargees"], latest["images_avec_url"]),
                 None, "off"),
                ("Erreurs", _fmt_int(latest["nb_erreurs"]),
                 _delta(latest, previous, "nb_erreurs"), "inverse"),
                ("Dates de publication manquantes", _fmt_int(latest["dates_manquantes"]),
                 _delta(latest, previous, "dates_manquantes"), "inverse"),
                ("Durée du run", _fmt_duree(latest["duree_secondes"]), None, "off"),
            ]
            if not pd.isna(latest["credits_restants"]):
                items.append(("Crédits API restants", _fmt_int(latest["credits_restants"]),
                              _delta(latest, previous, "credits_restants"), "off"))
            _metrics_grid(items)

    st.subheader("Transformation — nettoyage et préparation des données")
    latest, previous = _dernier_et_precedent(df, "transform")
    if latest is None:
        st.info("Aucun rapport de transformation disponible.")
    else:
        with st.container(border=True):
            st.markdown(f"**{_entete_run(latest)}**")
            _metrics_grid([
                ("Articles lus", _fmt_int(latest["articles_lus"]),
                 _delta(latest, previous, "articles_lus"), "normal"),
                ("Articles exportés", _fmt_int(latest["articles_produits"]),
                 _delta(latest, previous, "articles_produits"), "normal"),
                ("Doublons écartés", _fmt_int(latest["doublons"]),
                 _delta(latest, previous, "doublons"), "inverse"),
                ("Articles rejetés", _fmt_int(latest["articles_rejetes"]),
                 _delta(latest, previous, "articles_rejetes"), "inverse"),
                ("Problèmes de validation", _fmt_int(latest["problemes_validation"]),
                 _delta(latest, previous, "problemes_validation"), "inverse"),
                ("Erreurs", _fmt_int(latest["nb_erreurs"]),
                 _delta(latest, previous, "nb_erreurs"), "inverse"),
                ("Durée du run", _fmt_duree(latest["duree_secondes"]), None, "off"),
            ])

    st.subheader("Chargement — insertion en base PostgreSQL")
    latest, previous = _dernier_et_precedent(df, "load")
    if latest is None:
        st.info("Aucun rapport de chargement pour l'instant. Les prochains runs du "
                "pipeline load généreront des rapports dans ressources/data/load/.")
    else:
        with st.container(border=True):
            st.markdown(f"**{_entete_run(latest)}**")
            _metrics_grid([
                ("Articles insérés", _fmt_int(latest["articles_produits"]),
                 _delta(latest, previous, "articles_produits"), "normal"),
                ("Doublons ignorés", _fmt_int(latest["doublons"]),
                 _delta(latest, previous, "doublons"), "inverse"),
                ("Erreurs", _fmt_int(latest["nb_erreurs"]),
                 _delta(latest, previous, "nb_erreurs"), "inverse"),
                ("Durée du run", _fmt_duree(latest["duree_secondes"]), None, "off"),
            ])


# ---------------------------------------------------------------------------
# Onglet 2 : historique
# ---------------------------------------------------------------------------


def _vue_historique(df: pd.DataFrame) -> None:
    # --- filtres ---
    cols = st.columns(2)
    etapes = cols[0].multiselect(
        "Étapes affichées",
        options=["extract", "transform", "load"],
        default=["extract", "transform", "load"],
        format_func=lambda e: ETAPE_LABELS[e],
    )
    sources_dispo = sorted(df.loc[df["etape"] == "extract", "source"].unique())
    sources = cols[1].multiselect(
        "Sources d'extraction affichées",
        options=sources_dispo,
        default=sources_dispo,
    )

    sub = df[df["etape"].isin(etapes) & df["date"].notna()].copy()
    sub = sub[(sub["etape"] != "extract") | (sub["source"].isin(sources))]
    if sub.empty:
        st.warning("Aucun run ne correspond aux filtres sélectionnés.")
        return

    # --- articles produits par run ---
    st.subheader("Articles produits par run")
    sub["serie"] = sub.apply(
        lambda r: r["source"] if r["etape"] == "extract" else ETAPE_LABELS[r["etape"]],
        axis=1,
    )
    st.altair_chart(
        _graphique_temporel(sub, "articles_produits", "serie", "Articles produits"),
        width="stretch",
    )

    # --- durée des runs ---
    st.subheader("Durée des runs (secondes)")
    durees = sub.dropna(subset=["duree_secondes"]).copy()
    if durees.empty:
        st.caption("Disponible pour les runs exécutés après l'ajout du suivi de durée "
                   "dans les rapports (champ 'duree_secondes').")
    else:
        durees["etape"] = durees["etape"].map(ETAPE_LABELS)
        st.altair_chart(
            _graphique_temporel(durees, "duree_secondes", "etape", "Durée (s)"),
            width="stretch",
        )

    # --- taux de réussite des images ---
    st.subheader("Taux de réussite du téléchargement des images (%)")
    images = sub[(sub["etape"] == "extract") & sub["images_avec_url"].fillna(0).gt(0)].copy()
    if images.empty:
        st.caption("Aucune donnée image disponible pour les filtres sélectionnés.")
    else:
        images["taux_images"] = 100 * images["images_telechargees"] / images["images_avec_url"]
        st.altair_chart(
            _graphique_temporel(images, "taux_images", "source", "Taux de réussite (%)"),
            width="stretch",
        )

    # --- crédits API NewsData (coût) ---
    st.subheader("Crédits API NewsData restants")
    credits = sub.dropna(subset=["credits_restants"])
    if credits.empty:
        st.caption("Aucune donnée de crédits disponible (source NewsData uniquement).")
    else:
        st.altair_chart(
            _graphique_temporel(credits, "credits_restants", "source", "Crédits restants"),
            width="stretch",
        )

    # --- tableau détail ---
    st.subheader("Tous les runs")
    tableau = sub.copy()
    tableau["date"] = tableau["date"].dt.strftime("%d/%m/%Y %H:%M")
    tableau["etape"] = tableau["etape"].map(ETAPE_LABELS)
    tableau = tableau.rename(columns={
        "run_id": "Run",
        "date": "Date (UTC)",
        "etape": "Étape",
        "source": "Source",
        "articles_lus": "Articles lus",
        "articles_produits": "Articles produits",
        "nb_erreurs": "Erreurs",
        "duree_secondes": "Durée (s)",
        "images_telechargees": "Images téléchargées",
        "images_avec_url": "Images avec URL",
        "dates_manquantes": "Dates manquantes",
        "credits_restants": "Crédits API restants",
        "doublons": "Doublons",
        "articles_rejetes": "Articles rejetés",
        "problemes_validation": "Problèmes de validation",
        "chemin": "Fichier rapport",
    })
    colonnes = [c for c in [
        "Run", "Date (UTC)", "Étape", "Source", "Articles lus", "Articles produits",
        "Erreurs", "Durée (s)", "Images téléchargées", "Images avec URL",
        "Dates manquantes", "Crédits API restants", "Doublons", "Articles rejetés",
        "Problèmes de validation", "Fichier rapport",
    ] if c in tableau.columns]
    st.dataframe(tableau[colonnes], width="stretch", hide_index=True)


# ---------------------------------------------------------------------------
# Onglet 3 : aide
# ---------------------------------------------------------------------------


def _vue_aide() -> None:
    st.subheader("Comment lire ce tableau de bord ?")
    st.markdown("""
Ce tableau de bord résume le fonctionnement de la chaîne de traitement des
données (pipeline) en trois étapes : **extraction** (collecte des articles
auprès des sources), **transformation** (nettoyage et préparation) et
**chargement** (insertion en base de données).

**Encadrés « Derniers runs »** — pour chaque étape, les indicateurs du run le
plus récent. La petite flèche compare avec le run précédent de la même étape :
- sur *Articles*, elle indique la progression ou le recul de la collecte ;
- sur *Erreurs*, *Doublons*, *Articles rejetés*, la couleur est inversée :
  une augmentation s'affiche en rouge, c'est un signal d'alerte.

**Les indicateurs, en clair :**
- **Articles collectés / exportés / insérés** : combien d'articles sont sortis
  de chaque étape. Un écart entre étapes signale des pertes (rejets, doublons).
- **Taux de réussite images** : part des images téléchargées parmi celles qui
  avaient une URL. Un taux qui baisse peut indiquer des sources qui bloquent
  le téléchargement.
- **Dates de publication manquantes / problèmes de validation** : qualité des
  données collectées ; des valeurs élevées peuvent biaiser les analyses.
- **Durée du run** : temps d'exécution de l'étape (rapidité). « n/d » pour les
  runs antérieurs à l'ajout de cette mesure.
- **Crédits API restants** : quota restant de l'API NewsData.io (coût). S'il
  approche de zéro, la collecte NewsData s'arrêtera.

**Rafraîchissement automatique** — activable dans la barre latérale, il relit
les fichiers de rapports toutes les X secondes : un nouveau run apparaît sans
avoir à recharger la page. Désactivez-le si vous préférez rafraîchir
manuellement.
""")


# ---------------------------------------------------------------------------
# App
# ---------------------------------------------------------------------------


def render(data_dir: Path) -> None:
    """Charge les rapports et affiche les trois onglets (ré-exécuté à chaque refresh)."""
    df = load_rapports(data_dir)
    if df.empty:
        st.warning(f"Aucun rapport 'rapport_run_*.json' trouvé sous `{data_dir}`. "
                   "Vérifiez le dossier indiqué dans la barre latérale.")
        return

    dates = df["date"].dropna()
    if dates.empty:
        st.caption(f"{len(df)} rapport(s) chargé(s).")
    else:
        st.caption(f"{len(df)} rapport(s) chargé(s) — donnée la plus récente : "
                   f"{dates.max():%d/%m/%Y %H:%M} UTC")

    onglet_runs, onglet_histo, onglet_aide = st.tabs(
        ["Derniers runs", "Historique", "Aide"])
    with onglet_runs:
        _vue_derniers_runs(df)
    with onglet_histo:
        _vue_historique(df)
    with onglet_aide:
        _vue_aide()


def main() -> None:
    st.set_page_config(page_title="CheckItAI - KPIs du pipeline", layout="wide")
    st.title("CheckItAI — Suivi du pipeline de données")
    st.caption("Indicateurs clés des exécutions des pipelines d'extraction, de "
               "transformation et de chargement, lus depuis les rapports de run JSON.")

    with st.sidebar:
        st.header("Paramètres")
        data_dir = Path(st.text_input("Dossier des données", value=str(DEFAULT_DATA_DIR)))
        auto = st.checkbox("Rafraîchissement automatique", value=True)
        interval = st.selectbox(
            "Intervalle de rafraîchissement",
            options=[30, 60, 300],
            index=1,
            format_func=lambda s: f"{s} s" if s < 60 else f"{s // 60} min",
            disabled=not auto,
        )
        if st.button("Rafraîchir maintenant"):
            st.rerun()

    if auto:
        # fragment natif Streamlit >= 1.37 : re-exécute render() toutes les
        # `interval` secondes sans recharger toute la page
        @st.fragment(run_every=f"{interval}s")
        def _vue_auto():
            render(data_dir)

        _vue_auto()
    else:
        render(data_dir)


main()
