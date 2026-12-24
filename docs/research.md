# Recherche : LSP Grammalecte pour Zed

> **Note** : document de recherche initiale, rédigé au démarrage du projet (POC, décembre 2026).
> Il décrit l'état de l'art et les choix techniques de l'époque — certaines sections sont
> aujourd'hui obsolètes (ex. cible WASM `wasm32-wasip1`, remplacée par `wasm32-wasip2`).
> Pour l'état actuel du projet, voir le [README](../README.md) et le [CHANGELOG](../CHANGELOG.md).

## 1. Grammalecte — API et intégration

### 1.1 Deux façons d'utiliser Grammalecte en Python

**A. pygrammalecte (wrapper pip)**
- Package : `pip install pygrammalecte` (v1.5.2)
- Télécharge et installe Grammalecte v2.3.0 depuis grammalecte.net au premier usage
- API simple : `grammalecte_text(text)` et `grammalecte_file(path)` → générateurs de `GrammalecteMessage`
- Messages : `GrammalecteSpellingMessage` (line, start, end, word) et `GrammalecteGrammarMessage` (line, start, end, url, color, suggestions, message, rule, type)
- **Limitation** : appelle le CLI en subprocess, pas d'API streaming native

**B. API native Grammalecte (recommandée pour un LSP)**
- Source : `gc_core/py/grammar_checker.py` → classe `GrammarChecker`
- Installation : télécharger `Grammalecte-fr-vX.Y.Z.zip` depuis grammalecte.net, puis `pip install` le dossier extrait
- Usage :
  ```python
  import grammalecte
  oGrammarChecker = grammalecte.GrammarChecker("fr")
  oGrammarChecker.gce.setOptions({"html": True, "latex": True, "apos": False})
  aGrammErrs, aSpellErrs = oGrammarChecker.getParagraphErrors(sText, ...)
  # ou pour du JSON :
  sJSON = oGrammarChecker.getParagraphErrorsAsJSON(i, sText, ...)
  ```

### 1.2 Format des erreurs (dictionnaire Python)

Chaque erreur est un dict avec :
| Champ | Type | Description |
|-------|------|-------------|
| `nStart` | int | Offset début (0-based, dans le paragraphe) |
| `nEnd` | int | Offset fin (0-based, dans le paragraphe) |
| `sLineId` | str | ID ligne de règle (ex: "3167s") |
| `sRuleId` | str | ID règle (ex: "conf_voire_voir") |
| `sType` | str | Type d'option (ex: "conf", "bs", "typo") |
| `aColor` | [r,g,b] | Couleur associée à l'option |
| `sMessage` | str | Message d'erreur lisible |
| `aSuggestions` | [str] | Suggestions de correction |
| `URL` | str | URL d'explication de la règle |
| `sUnderlined` | str | (si bContext) texte soulignée |
| `sBefore`/`sAfter` | str | (si bContext) contexte |

Erreurs de spelling (depuis `oSpellChecker.parseParagraph`) :
| Champ | Description |
|-------|-------------|
| `nStart`/`nEnd` | Offsets |
| `sValue` | Mot non reconnu |
| `sType` | "WORD" |
| `aSuggestions` | Suggestions orthographiques |

### 1.3 Mapping positions paragraphe → positions document

`gc_core/py/text.py` fournit `convertToXY(aGrammErrs, aSpellErrs, lLineSet)` :
- `lLineSet` = liste de tuples `(line_number_y, start_x, end_x)` décrivant comment le paragraphe est divisé en lignes
- Convertit `nStart`/`nEnd` en `nStartY`/`nStartX`/`nEndY`/`nEndX`
- Utilisé par `getParagraphErrorsAsJSON` avec `lLineSet` passé en paramètre

`generateParagraphFromFile` / `generateParagraphFromBuffer` dans `grammalecte-cli.py` :
- Génère `(iParagraph, sParagraph, lLineSet)` pour chaque paragraphe
- `bConcatLines=False` : chaque ligne = un paragraphe
- `bConcatLines=True` : concatène les lignes non séparées par une ligne vide

### 1.4 Options `html` et `latex` — ATTENTION

Les options `{"html": True, "latex": True}` passées à `setOptions()` ne sont PAS un scrapeur de markup.
Ce sont des **toggles de règles grammaticales** (certaines règles sont conditionnées par ces options).
Grammalecte ne parse pas nativement le HTML/LaTeX/Markdown — il faut construire notre propre couche de scraping.

### 1.5 Options de règles disponibles

Définies dans `gc_lang/fr/options.txt`, groupes :
- `basic` : typo, apos, esp, nbsp, tu, maj, num, virg, unit, nf, liga, mapos, chim, ocr
- `gramm` : conf, sgpl, gn
- `verbs` : infi, gv, ppas, imp, inte, vmode
- `style` : bs, pleo, redon1, redon2, neg
- `misc` : date, mc
- `debug` : idrule

On peut aussi désactiver des règles individuelles : `oGrammarChecker.gce.ignoreRule(sRuleId)`

---

## 2. Architecture ltex-ls (référence pour le scraping)

### 2.1 Pipeline général
1. Le client LSP envoie le document (LaTeX, Markdown, etc.)
2. ltex-ls **scrape** le markup → extrait le texte brut + **offset map**
3. Le texte brut est envoyé à LanguageTool
4. Les erreurs retournées sont **mappées** vers les positions originales via l'offset map
5. Diagnostics publiés au client LSP

### 2.2 Settings LaTeX de ltex (à reproduire)

**`ltex.latex.commands`** — mapping commande → action :
| Action | Comportement |
|--------|-------------|
| `"default"` | Nom de commande ignoré, arguments conservés |
| `"ignore"` | Commande + arguments entièrement ignorés |
| `"dummy"` | Remplacé par un mot factice (Dummy0, Dummy1...) |

Exemple : `{"\\label{}": "ignore", "\\cite{}": "dummy", "\\documentclass[]{}": "ignore"}`

**`ltex.latex.environments`** — mapping environnement → action :
| Action | Comportement |
|--------|-------------|
| `"default"` | Arguments ignorés, contenu conservé |
| `"ignore"` | Environnement + arguments + contenu ignorés |

Exemple : `{"lstlisting": "ignore", "verbatim": "ignore"}`

**`ltex.markdown.nodes`** — mapping type de nœud Markdown → action (même valeurs)

### 2.3 Autres settings utiles
- `ltex.dictionary` : mots supplémentaires à ignorer (par langue)
- `ltex.hiddenFalsePositives` : masque des diagnostics par règle + phrase (regex)
- `ltex.disabledRules` / `ltex.enableRules` : activation/désactivation de règles
- `ltex.language` : langue (pour nous : "fr" uniquement)

---

## 3. Zed — Extension LSP

### 3.1 Structure d'une extension Zed
- Rust compilé en WASM (`wasm32-wasip1`)
- `extension.toml` déclare le language server et les langages supportés
- Implémente le trait `zed_extension_api::Extension`

### 3.2 Référence : zed-ltex (vitallium/zed-ltex)
```toml
[language_servers.ltex]
name = "LTeX"
languages = ["LaTeX", "Markdown", "Plain Text", "reST", "Git Commit", "HTML", "Typst"]
```
Le code Rust :
1. Cherche un binaire custom dans les settings LSP
2. Cherche `ltex-ls-plus` dans le PATH
3. Sinon, télécharge depuis GitHub releases
4. Retourne la commande à lancer

### 3.3 Pour notre extension Zed
- Le "binaire" sera un script Python (notre serveur LSP)
- L'extension Zed devra vérifier que Python + grammalecte sont installés
- Ou bundler une version standalone (PyInstaller?) — à décider

---

## 4. Stack technique recommandée

### 4.1 Serveur LSP
- **pygls** (v3.0.0) : bibliothèque Python pour créer des serveurs LSP
  - `LanguageServer` class, décorateurs `@server.feature(...)`
  - `publish_diagnostics(uri, diagnostics)` pour pousser les diagnostics
  - Support `textDocument/didOpen`, `textDocument/didChange`, etc.
- Alternative : `python-lsp-server` (trop lourd, pas adapté)

### 4.2 Moteur de vérification
- **API native Grammalecte** (`grammalecte.GrammarChecker`) plutôt que pygrammalecte
  - Pas de subprocess, appel direct en processus
  - Accès aux options de règles, dictionnaires custom, etc.

### 4.3 Scraping markup (étape 2)
- **Markdown** : parser comme `markdown-it-py` ou `mistune` pour l'AST, puis visitor pattern
- **LaTeX** : parser custom basé sur regex + machine à états (comme ltex-ls le fait)
- **Offset mapping** : maintenir une table de correspondance positions scraped ↔ positions originales
  - Approche : remplacer les éléments ignorés par des espaces (même longueur) ou par des dummy words
  - Ou : construire une liste de segments `(start_orig, end_orig, start_scraped, end_scraped)`

---

## 5. Faisabilité par étape

### Étape 1 — POC texte brut + Markdown : FAISABLE
- Texte brut : trivial, passer directement à Grammalecte
- Markdown : scraper les blocs de code, liens, images, etc. + offset mapping
- pygls pour le serveur LSP
- Extension Zed minimale qui lance le script Python

### Étape 2 — LaTeX avec règles ignore/dummy : FAISABLE (plus de travail)
- Parser LaTeX custom (commandes, environnements, math)
- Système de configuration type `ltex.latex.commands` / `ltex.latex.environments`
- Offset mapping robuste
- Settings Zed pour la configuration

### Risques identifiés
1. **Performance** : Grammalecte est plus lent que LanguageTool sur gros documents
   → Mitigation : debounce, vérification incrémentale, cache
2. **Offset mapping** : le point le plus délicat, surtout avec du LaTeX complexe
   → Mitigation : approche "remplacement par espaces de même longueur" plutôt que mapping de segments
3. **Distribution** : Grammalecte nécessite un téléchargement séparé
   → Mitigation : script d'installation, ou bundle avec PyInstaller
4. **Grammalecte n'a pas de scraping natif** : contrairement à LanguageTool+ltex-ls
   → C'est nous qui devons tout construire

---

## 6. Références

- Grammalecte : https://github.com/Pofilo/grammalecte (mirror), https://grammalecte.net
- pygrammalecte : https://github.com/vpoulailleau/pygrammalecte
- ltex-ls : https://github.com/valentjn/ltex-ls
- ltex-ls-plus : https://github.com/ltex-plus/ltex-ls-plus
- ltex settings : https://valentjn.github.io/ltex/settings.html
- zed-ltex : https://github.com/vitallium/zed-ltex
- Zed extensions : https://zed.dev/docs/extensions/languages
- pygls : https://pygls.readthedocs.io/
- vscode-grammalecte (référence mapping positions) : https://github.com/GreatWizard/vscode-grammalecte

---

## 7. Notes d'implémentation et améliorations futures

### 7.1 Dummy words tronqués pour maths courtes (2026-12-22)

**Constat** : Quand une expression mathématique inline est plus courte que le dummy word
("Jimmy-0" = 7 chars), le dummy est tronqué. Ex: `$x$` (3 chars) → `Jim`.

**Problème potentiel** : La troncature fait perdre le numéro d'unicité.
`$x$` et `$y$` (tous deux 3 chars) deviennent tous deux `Jim`.
Si deux maths courts sont adjacents : "Les Jim Jim variables" → déclenche un `doublon`
en interne (filtré par `overlaps_scraped()`, donc invisible pour l'utilisateur).

**Comportement actuel** : Acceptable — aucun faux positif visible, tous les artefacts
sont filtrés.

**Amélioration possible** (si le besoin se fait sentir) : utiliser des dummy courts
qui préservent le numéro :

| Longueur | Dummy actuel | Dummy proposé |
|----------|-------------|---------------|
| 3 chars | `Jim` | `J-0` |
| 4 chars | `Jimm` | `Ji-0` |
| 5 chars | `Jimmy` | `Jim-0` |
| 6 chars | `Jimmy-` | `Jmmy-0` |
| 7+ chars | `Jimmy-0` | `Jimmy-0` |

### 7.2 Variantes contextuelles des dummy words (ltex-ls)

ltex-ls supporte 3 variantes de dummy selon le contexte grammatical :
- `dummy` : cas général → `Jimmy-0`
- `pluralDummy` : si le mot remplacé est pluriel → `Jimmys-0`
- `vowelDummy` : si précédé d'une élision (l', d', j') → `Ina-0` (pour "l'Ina-0")

Le `DummyGenerator` implémente déjà ces variantes (`plural=True`, `vowel=True`), mais
la détection automatique du contexte (pluriel, élision) n'est pas encore branchée
dans le scraper. À faire si des faux positifs apparaissent sur ce point.

### 7.3 Retour terrain : test sur document réel (2026-12-22)

Test effectué sur un document Markdown réel (10.7 Ko, avec tableaux, maths LaTeX, blocs de code C).

**118 diagnostics publiés**, répartition :

| Catégorie | Count | Verdict |
|-----------|-------|---------|
| `esp_milieu_ligne` | 31 | **Faux positif** — tableaux Markdown non scrapés |
| `nbsp_avant_deux_points` | 34 | Vraie erreur (typographie française) |
| `spelling` | 15 | Partiellement faux positif — acronymes de tableau (AJ, CQFD, etc.) |
| `typo_tiret_début_ligne` | 8 | **Faux positif** — marqueurs de liste `- ` pris pour des tirets |
| `esp_début_ligne` | 8 | **Faux positif** — indentation listes/blockquotes non scrapée |
| `typo_guillemets` | 7 | Vraie erreur |
| `typo_tiret_incise2` | 4 | À vérifier |
| `typo_points_suspension1` | 2 | Vraie erreur |
| Autres | 9 | Vraies erreurs ou à vérifier |

**Faux positifs identifiés à corriger :**

1. **Tables Markdown** (impact: ~31+15 diagnostics) — Le scraper ne gère pas les
   tableaux. Les espaces de padding `| AJ       | ...` sont vus par Grammalecte.
   Fix: détecter les lignes de tableau (`| ... |`), blanker les `|` et le padding,
   garder le contenu des cellules.

2. **Marqueurs de liste** (impact: ~8 diagnostics) — Les `- `, `* `, `+ ` en début
   de ligne sont pris pour des tirets de dialogue. Fix: blanker le marqueur de liste.

3. **Blockquotes** (impact: ~8 diagnostics) — Les `> ` en début de ligne ne sont pas
   scrapés. Fix: blanker le marqueur `> `.

4. **Regex math `$<$`** (impact: 1 diagnostic) — `$<$` (comparaison "inférieur à" en
   langage SMS) est détecté comme du math inline. Fix: exclure les patterns `$<`,
   `$>`, `$<=`, `$>=` du regex math.

**Points validés :**
- Maths LaTeX (`$\forall n \in \mathbb{N}$`, `$P(n)$`, etc.) : correctement scrapées en dummy
- Blocs de code C fenced : correctement ignorés
- Code inline (`` `min` ``, `` `max` ``, etc.) : correctement scrapé en dummy
- URLs de liens : correctement ignorées
