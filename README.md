# DataWizflow AI

Plateforme locale pour interroger une base ou un fichier en langage naturel, exécuter du SQL en lecture seule, visualiser le résultat et exporter.

Le modèle tourne via [Ollama](https://ollama.com) sur votre machine. Les mots de passe de connexion sont chiffrés. Le graphique n'exécute pas de Python généré : le modèle propose une spécification JSON, validée avant affichage.

## Démarrage

Prérequis : Python 3.11 et Ollama.

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy config\.env-template .env
ollama pull mistral
python scripts/generate_demo_db.py
python -m streamlit run app.py
```

Ouvrez l'URL affichée par Streamlit, en général `http://localhost:8501`.

La voix demande Whisper et ffmpeg. Sans ces deux outils, le reste de l'application fonctionne.

```powershell
winget install Gyan.FFmpeg
pip install torch --index-url https://download.pytorch.org/whl/cpu
pip install openai-whisper==20240930 --no-build-isolation
```

Le premier clic sur Transcrire télécharge le modèle indiqué par `WHISPER_MODEL` (par défaut `small`). Le texte apparaît dans la zone de question : relisez-le avant de générer le SQL.

## Parcours

1. **Connexion et sources** : profil SQLite, PostgreSQL, MySQL ou MSSQL, test de connexion, schéma, ou dépôt d'un CSV, Excel, Parquet ou JSON.
2. **NL2SQL** : question en français ou en anglais, SQL éditable, vérification, exécution, export CSV / Excel / Parquet, historique et vues.
3. **DataViz** : graphique Plotly à partir du dernier résultat, d'un fichier chargé, ou d'un nouvel upload. La spécification JSON (type, colonnes, agrégation) reste éditable.
4. **Assistant** : conseils, explication du dernier résultat, squelette de notebook.
5. **Configuration** : URL Ollama, modèle, température, délai, librairie par défaut, thème, diagnostics, journaux.

Le sélecteur FR / EN est dans la barre latérale de chaque page. Il change les textes de l'interface et la langue demandée au modèle.

## Sécurité

- Le SQL passe un filtre : une seule instruction, commençant par `SELECT` ou `WITH`, sans mot-clé d'écriture. Ce filtre est une première barrière. Un alias comme `AS copy` reste accepté. Connectez l'application avec un compte en lecture seule : le filtre ne remplace pas ce compte.
- La connexion est aussi mise en lecture seule côté serveur pour SQLite, PostgreSQL et MySQL. Le délai de 30 secondes s'applique à ces trois dialectes. Sur SQLite, il interrompt la requête.
- SQLite, PostgreSQL et MySQL reçoivent un `LIMIT` autour de la requête. SQL Server n'est pas enveloppé : un `WITH` ou un `ORDER BY` dans une sous-requête y est refusé. Le plafond est appliqué à la lecture. Le délai est posé sur le curseur, et la session n'est pas passée en lecture seule. Ce chemin n'a pas été exécuté sur un serveur SQL Server.
- DataViz : le modèle produit une spécification JSON (type de graphique, colonnes, agrégation). Elle est validée, puis rendue avec Plotly. Aucun code Python généré n'est exécuté. Le choix Matplotlib n'est plus proposé.
- Les mots de passe des connexions sont chiffrés avec Fernet. La clé reste sur la machine (`FERNET_KEY` ou `config/.fernet_key`) : cela évite une fuite dans Git, pas un accès à la machine.
- Authentification optionnelle par identifiant et mot de passe haché (PBKDF2), activée par défaut si `APP_ENV=production`.
- Les appels Ollama sont espacés d'au moins une seconde.
- Un fichier déposé est plafonné à 25 Mo. Au-delà de 200 000 lignes ou 200 colonnes, seules les premières sont chargées, avec un avertissement.

## Démo

`scripts/generate_demo_db.py` crée `db/demo.db` avec les tables `regions`, `products`, `dates` et `sales` (500 ventes en 2024). Un petit CSV est aussi dans `examples/ventes_exemple.csv`.

Parcours à montrer, une fois l'application ouverte :

1. **Connexion et sources** : le profil `demo` pointe vers `db/demo.db`. Le test de connexion affiche le schéma, clés étrangères comprises.
2. **NL2SQL** : charger l'exemple « Revenu par région », relire le SQL, puis **Valider et exécuter**. Le tableau se filtre, s'exporte en CSV, Excel, Parquet ou rapport PDF. **Lire le résultat** énonce le nombre de lignes, les colonnes et la première ligne (voix Windows).
3. **DataViz** : source « Dernier résultat NL2SQL », exemple proposé à partir des colonnes, spécification JSON à relire, puis graphique Plotly téléchargeable en HTML.
4. **Assistant** : expliquer ce dernier résultat, ou demander un squelette de notebook.
5. **Configuration** : URL Ollama, modèle, température, et diagnostics (Ollama, base, Whisper).

Accueil :

![Accueil de DataWizflow AI](docs/accueil.png)

NL2SQL, question « Revenu total par région » sur `db/demo.db` (SQL relu, puis 4 lignes) :

![Question, SQL et résultat par région](docs/nl2sql.png)

DataViz, spécification JSON relue, puis graphique Plotly :

![Spécification JSON du graphique](docs/dataviz-spec.png)

![Revenu par région en barres](docs/dataviz.png)

Le sélecteur de langue de la barre latérale change les libellés et la langue demandée au modèle.

## Code

`app.py` est la page d'accueil. Chaque écran de `pages/` a sa propre barre latérale : la langue et la source active vivent dans `st.session_state`, initialisées par `utils/ui.py`.

| Module | Rôle |
| --- | --- |
| `services/config_manager.py` | Lit `config/config.yaml` et remplace les variables `${ENV}` sans réécrire les secrets dans le fichier. |
| `services/connection_store.py` | Profils de connexion. Le mot de passe est chiffré avec Fernet. L'URL affichée est masquée. |
| `services/sql_executor.py` | Connexion SQLAlchemy, schéma, `EXPLAIN`, `SELECT` avec délai et nombre de lignes plafonné. |
| `services/schema_service.py` | Schéma en texte, dialecte compris, pour le prompt. |
| `utils/sql_safety.py` | N'accepte que `SELECT` et `WITH`. Ajoute un `LIMIT`. Pour SQL Server, laisse la requête intacte. |
| `utils/nl2sql_prompts.py` | Consigne FR/EN envoyée à Ollama, avec le dialecte de la source. |
| `services/ollama_service.py` | Génère le SQL, la spécification de graphique, ou la réponse de l'assistant. |
| `services/history_store.py` | Historique des requêtes et vues sauvegardées, dans une base SQLite interne. |
| `services/file_loader.py` | CSV, Excel, Parquet, JSON. Refuse un format inconnu et tronque un tableau trop grand. |
| `services/dataset_store.py` | Recopie un fichier dans un SQLite de session pour que NL2SQL puisse l'interroger. |
| `services/speech_to_text.py` | Transcription Whisper. Si PyTorch ne se charge pas dans Streamlit, un processus séparé prend le relais. |
| `services/text_to_speech.py` | Résumé parlé du tableau, via les voix Windows. |
| `services/dataviz_engine.py` | Valide la spécification JSON et construit le graphique Plotly. Pas d'`exec`. |
| `utils/formatters.py` | Export CSV, Excel, Parquet et rapport PDF. |
| `utils/i18n.py` | Tous les textes FR/EN. |
| `utils/rate_limit.py` | Au plus un appel Ollama par seconde. |
| `utils/auth.py` | Barrière optionnelle, mot de passe PBKDF2. |
| `utils/logger.py` | Journal tournant dans `logs/app.log`. |
| `pages/1_Connexion_et_Sources.py` | Profils, schéma, SQL de contrôle, dépôt de fichiers. |
| `pages/2_NL2SQL.py` | Question, voix, SQL, résultat, exports, historique. |
| `pages/3_DataViz.py` | Question, spécification, graphique. |
| `pages/4_Assistant.py` | Chat, explication, squelette de notebook. |
| `pages/5_Configuration.py` | Réglages Ollama et diagnostics. |

Les prompts de graphique et d'assistant sont dans `utils/dataviz_prompts.py` et `utils/assistant_prompts.py`.

## Tests

```powershell
pytest -q
```

Cette commande ne lance que le dossier `tests/`. Elle ne démarre pas Ollama. Le test de synthèse vocale simule PowerShell : il ne vérifie pas les voix Windows. Ce chemin réel reste manuel, sur une machine Windows.

`scripts/ping_ollama.py` et `scripts/try_generate_sql.py` sont des essais manuels. Ils appellent un Ollama local et ne font pas partie de `pytest`.

## Docker

Sans profil supplémentaire, l'application joint Ollama sur la machine hôte via `host.docker.internal`. L'entrée `host-gateway` rend cette adresse utilisable aussi sous Linux.

```powershell
docker compose up --build
```

Pour lancer Ollama dans Compose, l'application l'appelle par le nom du service :

```powershell
$env:OLLAMA_URL = "http://ollama:11434"
docker compose --profile with-ollama up --build
```

## Ce qui reste optionnel

**Lire le résultat**, sur NL2SQL, énonce un résumé du tableau avec les voix Windows (français ou anglais, selon la langue de l'interface).

Le rapport PDF d'une requête NL2SQL contient la question, le SQL exécuté et les premières lignes du tableau filtré.

Le cahier des charges marque encore comme bonus les alertes et l'intégration Git.
