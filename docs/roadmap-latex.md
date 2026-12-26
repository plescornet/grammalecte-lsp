# Roadmap LaTeX

Support LaTeX avec un niveau de customisation comparable à ltex-ls.

> **État actuel : v0.3.2 publiée** — phases 1 à 4 terminées (parser, signatures, configuration utilisateur, quick fixes).
> Prochaine étape : **phase 5 — finitions (v0.4.x)** : babel, beamer, tikz, minted/listings.

## Analyse de l'existant

### ltex-ls (référence)

**711 signatures de commandes** par défaut + **~15 environnements** + environnements babel.

**3 actions** par commande/environnement :

| Action | Commande | Environnement |
|--------|----------|---------------|
| `Default` | Nom ignoré, arguments conservés | Arguments ignorés, contenu conservé |
| `Ignore` | Commande + arguments ignorés | Tout ignoré (args + contenu) |
| `Dummy` | Remplacé par un dummy word (`Jimmy-N`) | — |

**Format des prototypes de commandes** : `\cite{}`, `\cite[]{}`, `\cite[][] {}`, `\Autocites()()[][]{}()`
- `{}` = argument obligatoire entre accolades
- `[]` = argument optionnel entre crochets
- `()` = argument entre parenthèses

**Commandes par défaut notable** :
- `\cite`, `\ref`, `\label`, `\pageref`, `\eqref` → `Dummy` (références = mots dans la phrase)
- `\documentclass`, `\usepackage`, `\includegraphics` → `Ignore`
- `\textbf`, `\textit`, `\emph` → `Default` (le contenu est du texte à vérifier)
- `\url`, `\href{}{}` → `Ignore` (URLs)
- `\item` → `Default` (marqueur de liste)

**Environnements par défaut en `Ignore`** :
`verbatim`, `lstlisting`, `minted`, `tikzpicture`, `textpos`, `frame` (beamer), langues babel

**Environnements math** (détectés automatiquement) :
`math`, `displaymath`, `equation`, `equation*`, `align`, `align*`, `gather`, `multline`, `eqnarray`, `$$...$$`, `\[...\]`, `\(...\)`

### latex-workshop

Ne fait pas de correction grammaticale lui-même. Délègue à ltex/ltex-plus.
La customisation se fait via les settings ltex (`ltex.latex.commands`, `ltex.latex.environments`).

---

## Roadmap d'implémentation

### Phase 1 — Parser LaTeX de base (v0.2.0) — ✅ FAIT

- [x] **Détection des commentaires** `%...` → IGNORE (avec support `\%`)
- [x] **Détection des environnements** `\begin{env}...\end{env}`
  - Scanner avec nesting (mode stack)
  - Math environments (liste exacte ltex-ls) → IGNORE
  - Verbatim environments → IGNORE
  - Environnements inconnus → Default (blank \begin/\end, garde contenu)
- [x] **Détection des commandes** `\commande{arg}[opt]`
  - Scanner caractère par caractère avec balanced braces
  - Gestion des accolades/crochets imbriqués
- [x] **Détection du math inline** `$...$`, `\(...\)` → DUMMY
- [x] **Détection du math display** `$$...$$`, `\[...\]` → IGNORE
- [x] **Leading whitespace** blanké (évite esp_début_ligne FPs)
- [x] **Accolades/crochets orphelins** blankés
- [x] **`~` (non-breaking space)** → espace normal
- [x] **`\item`** avec support label optionnel `[...]`

### Phase 2 — Système de signatures (v0.2.0) — ✅ FAIT

- [x] **Format de prototype** : `\cite{}`, `\cite[]{}`, `\href{}{}`
  - Parser le prototype en (command_name, [arg_types])
  - Support `{}`, `[]`, `()` comme types d'arguments
  - Support `*` (variante étoilée)
- [x] **3 actions** : `default`, `ignore`, `dummy`
  - `default` : nom blanki, arguments conservés (commandes inconnues)
  - `ignore` : tout blanki (commande + args)
  - `dummy` : remplacé par `Jimmy-N` paddé
- [x] **Liste par défaut** : **642 commandes** extraites de ltex-ls
  - Fichier : `latex_defaults.py` (généré depuis les sources Kotlin ltex-ls)
  - 278 Ignore, 364 Dummy (dont 62 pluriels)
  - **11 environnements** + **102 mappings babel**
- [x] **Tests** : 20 tests LaTeX (65 au total)

### Phase 3 — Configuration utilisateur (v0.3.0) — ✅ FAIT

- [x] **Settings `latexCommands`** dans settings.json :
  ```json
  {
    "grammalecte": {
      "latexCommands": {
        "\\zcref{}": "dummy",
        "\\ocaml{}": "ignore",
        "\\enquote{}": "default"
      }
    }
  }
  ```
- [x] **Settings `latexEnvironments`** :
  ```json
  {
    "grammalecte": {
      "latexEnvironments": {
        "ocamlcode": "ignore",
        "competences": "default"
      }
    }
  }
  ```
- [x] **Merge** : config utilisateur écrase les défauts (pattern ltex-ls)
  - Implémenté via `_build_command_map(user_commands)` et `_build_env_actions(user_environments)`
  - Les entrées utilisateur remplacent les défauts avec la même signature
- [x] **Fichiers externes** : `~/.config/grammalecte/latex_commands.txt` et `latex_environments.txt`
  - Format `prototype=action` une par ligne, `#` pour commentaires
  - Chargés au démarrage et au changement de config
- [x] **Règles désactivées par défaut pour LaTeX** : `nbsp_avant_*`, `nbsp_ajout_avant_*`, `unit_nbsp_*` (gérées par babel)
  - Configurable via `latexDisabledRules`
- [x] **Cache scraper invalidé** quand la config change

### Phase 4 — Quick fixes LaTeX (v0.3.2) — ✅ FAIT

- [x] **« Ignorer \commande »** sur un faux positif → ajoute à `latexCommands` en `ignore`
- [x] **« Ignorer l'environnement »** → ajoute à `latexEnvironments` en `ignore`
- [x] **« Remplacer par dummy »** → ajoute en `dummy`
- [x] Persistance via `~/.config/grammalecte/latex_commands.txt` et `latex_environments.txt`
  - Upsert : ré-appliquer une action remplace la ligne existante (pas de doublon)
  - Détection de la commande/environnement la plus interne (commandes imbriquées supportées)
  - Re-vérification immédiate des documents ouverts après le changement

### Phase 5 — Finitions (v0.4.x)

- [ ] **Support babel** : détection `\begin{otherlanguage}{english}` → change la langue
- [ ] **Support beamer** : `\begin{frame}`, `\frametitle`, `\begin{block}`
- [ ] **Support tikz** : `\begin{tikzpicture}` → IGNORE par défaut
- [ ] **Support minted/listings** : options de configuration du package
- [ ] **Détection du mode math dans le texte** : `\(`, `\)`, `$` escapés `\$`
- [ ] **Tests** : suite de tests sur des documents LaTeX réels

### Phase 6 — Magic comments (v0.5.0)

Permettre à l'utilisateur de désactiver la vérification sur des zones du document
via des commentaires spéciaux, sur le modèle ltex-ls (`% ltex: enabled=false`).

- [ ] **`% grammalecte: disable`** / **`% grammalecte: enable`** — désactiver/réactiver
  la vérification à partir de cette ligne (bloc délimité par deux commentaires)
- [ ] **`% grammalecte: disable-next-line`** — ignorer uniquement la ligne suivante
- [ ] **`% grammalecte: disable-file`** — désactiver tout le fichier
  (doit apparaître dans les premières lignes)
- [ ] Support Markdown : `<!-- grammalecte: disable -->` / `<!-- grammalecte: enable -->`
- [ ] Les zones désactivées sont blankées (offset-preserving) et les diagnostics
  qui les chevauchent sont filtrés

---

## Futur / non prévu

### Support de l'anglais (et autres langues)

**Grammalecte est un correcteur uniquement français.** Il n'y a pas de moteur
grammatical anglais, pas de dictionnaire anglais, pas de support multilingue.
Le package ne contient qu'un dossier `fr/`.

Conséquence : tout texte anglais dans les documents (citations `\dictum{...}`,
termes techniques, etc.) génère des faux positifs "Mot inconnu".

**Solutions de contournement :**
- Ajouter les mots anglais récurrents à `~/.config/grammalecte/dictionary.txt`
- Utiliser les magic comments (Phase 6) pour désactiver les zones en anglais
- Garder ltex/LanguageTool en parallèle pour le texte anglais
- Le support babel (Phase 5) permettra de détecter les changements de langue
  et d'ignorer automatiquement les blocs dans une autre langue

**Décision** : ne pas implémenter de moteur anglais. Grammalecte reste un outil
français. Pour le multilingue, utiliser ltex-ls en complément.

---

## Structure technique

```
server/grammalecte_lsp/scraping/
├── base.py          # Existant : BaseScraper, DummyGenerator, CellSegment
├── markdown.py      # Existant : MarkdownScraper
├── latex.py         # NOUVEAU : LatexScraper
│   ├── LatexScraper
│   ├── CommandSignature (parse \cite[]{} → regex)
│   ├── EnvironmentSignature
│   └── DEFAULT_COMMANDS / DEFAULT_ENVIRONMENTS
└── __init__.py      # Export LatexScraper
```

## Configuration settings.json (cible)

```json
{
  "lsp": {
    "grammalecte-lsp": {
      "settings": {
        "grammalecte": {
          "latexCommands": {
            "\\cite{}": "dummy",
            "\\cite[]{}": "dummy",
            "\\myref{}": "ignore",
            "\\textbf{}": "default"
          },
          "latexEnvironments": {
            "lstlisting": "ignore",
            "verbatim": "ignore",
            "minted": "ignore",
            "tikzpicture": "ignore",
            "mycustomenv": "ignore"
          }
        }
      }
    }
  }
}
```

## Fichiers externes (persistance quick fixes)

```
~/.config/grammalecte/
├── dictionary.txt          # Existant
├── disabled_rules.txt      # Existant
├── latex_commands.txt      # NOUVEAU : \cite{}=dummy
└── latex_environments.txt  # NOUVEAU : lstlisting=ignore
```

Format : `prototype=action` une par ligne, `#` pour commentaires.

---

## Known issues (v0.3.2)

Sur un document LaTeX réel avec config utilisateur :
- Réduction significative des faux positifs grâce à la configuration des commandes
  et environnements personnalisés
- Erreurs restantes, dont :
  - Texte anglais dans les citations → Grammalecte est français uniquement (voir "Futur / non prévu")
  - Termes techniques et noms propres → dictionnaire utilisateur
  - Mots français absents du dictionnaire Grammalecte
  - Quelques vraies fautes de grammaire/typo (légitimes)
