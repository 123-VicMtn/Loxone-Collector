# Loxone Collector — mémoire du projet

Collecteur de données Loxone + dashboard web. Brique de collecte du projet
plus large **MCP-Loxone** (récupérer les valeurs de plusieurs miniservers
Loxone pour ensuite générer des factures / décomptes de charges par
appartement). L'historique complet des décisions vit dans le doc projet
Claude "MCP-Loxone" (`loxone-collector-architecture.md`) ; ce fichier-ci est
le résumé opérationnel pour travailler dans ce dépôt sans avoir à tout
réexpliquer.

**Cible de déploiement (mise à jour 2026-08-26)** : le projet visait à
l'origine un Raspberry Pi 4B (2 Go RAM, carte SD 32 Go) -- c'est là que la
v1 a été validée en prod. Décision confirmée le 2026-08-26 : la cible passe
à un PC dédié (Lenovo ThinkCentre M70S Gen3) sous **Ubuntu Server**, pour
héberger les 3 sites suivis en parallèle (voir "Infrastructure serveur
interne" dans le doc projet). **Il n'y a donc plus de contrainte matérielle
réelle** (RAM/CPU/usure de carte SD) -- à garder en tête pour toute future
décision d'architecture (choix de dépendances, framework frontend, etc.) :
les raisons historiques de minimalisme (Pi 2 Go, SD card) ne s'appliquent
plus, seule la simplicité de maintenance pour un développeur solo reste un
critère valable.

**En production depuis le 2026-10-30 sur un VPS Infomaniak, avec Docker**
(voir « Déploiement VPS — 2026-10-30 »). Le PC Ubuntu Server n'est plus
la cible. **Le Mac ne collecte plus** : ne jamais y relancer `app.py
config.yaml` contre les vrais Miniservers (deux collecteurs).

**Structure du dépôt (mise à jour 2026-10-27)** : le code Python est un
paquet, `backend/src/loxone_collector/` (`app.py`, `db.py`, `config.py`,
etc.), installé en mode éditable dans le venv (`pip install -e backend`) ;
scripts, tests, config et données restent sous `backend/` (voir « Découpage
du code », 2026-10-27, plus bas). Le venv Python reste à la racine du repo.
`frontend/` (SPA Vue) est resté un dossier séparé, inchangé par ce
nettoyage. **Partout dans ce fichier, une mention nue de `app.py`,
`db.py`, `scripts/...` etc. (y compris dans les sections historiques
datées ci-dessous, écrites avant ce déplacement) désigne le fichier sous
`backend/`** (et, pour les modules, sous `backend/src/loxone_collector/`)
-- pas la peine de préfixer chaque occurrence individuellement.

## Ce qui fonctionne aujourd'hui

- Poller Python (thread de fond dans `app.py`) qui interroge un ou plusieurs
  Miniservers Loxone via l'API locale HTTP (Basic Auth) — structure
  (`/data/LoxAPP3.json`) + valeurs (`/jdev/sps/io/<uuid>`) — et écrit en
  SQLite (`db.py`).
- Classification automatique par appartement (regex `APPxx`) et type de
  ressource (eau chaude/froide, énergie solaire/réseau/injectée/consommée)
  — `classification.py`. Corrections manuelles via `/admin`, jamais écrasées
  ensuite (flags `apartment_manual`/`resource_type_manual` en base).
  **Règle stricte : ne jamais faire écrire le poller sur une valeur dont le
  flag `_manual` est à 1.**
- **Backend 100% API** : `app.py` ne sert plus aucune page HTML, uniquement
  du JSON (`/api/*`, `/health`). Le **frontend est une SPA Vue 3 +
  TypeScript + Tailwind autonome** (`frontend/`, un seul build, `vue-router`
  en mode history), qui tourne
  sur sa propre origine/hébergement et ne parle au backend que via HTTP.
  Une barre latérale commune (`shared/components/AppSidebar.vue`,
  montée dans `App.vue`, absente de `/login`), en deux parties :
  **Équipements** (Communication, Matériels) et **Outils** (Graphiques,
  Décompte). Classification est masquée (`SHOW_CLASSIFICATION` dans
  `AppSidebar.vue`) ; `/admin` reste en place pour un admin. Le compte est en bas.
  Le site affiché est mémorisé (`site-actif`) et partagé par les outils
  et la liste de matériels.
  Fixe à partir de 1024 px ; en dessous, tiroir ouvert depuis une barre
  du haut.
  Graphiques (`/`) : bilan depuis minuit et courbe du site choisi.
  Matériels (`/equipements/materiels`) : dernier index de chaque compteur.
  **Mode avancé**
  (l'ancien Explorer, confirmation avant d'entrer ; seule vue qui affiche
  la sidebar capteurs) est masqué provisoirement depuis le 2026-10-02
  (`SHOW_ADVANCED_TAB` dans `DashboardPage.vue`). Les onglets Énergie et
  Consommations par zone ont été retirés le 2026-09-25.
- **Authentification + rôles** (Flask-Login) : app complètement fermée,
  accès donné au cas par cas. Deux rôles : `admin` (tous les sites,
  lecture/écriture) et `user` (lecture seule, uniquement les sites
  explicitement accordés -- un compte peut couvrir plusieurs sites). Toutes
  les routes API protégées (`@login_required`/`@admin_required` selon
  l'action) sauf `/health`, `/api/login`, `/api/me`. Page de connexion Vue
  (`/login`) + garde de route + redirection automatique sur session
  expirée en cours de navigation + UI adaptée au rôle (liens/formulaires
  d'admin masqués pour un `user`) -- end-to-end complet et utilisable.
  Comptes gérés via `scripts/create_admin_user.py` (créer/lister/révoquer/
  accorder-retirer un site/changer de rôle), pas d'interface web de
  gestion (voir sections "Authentification backend" / "Authentification
  frontend" / "Rôles utilisateurs", 2026-09-24).
- En production sur le VPS (Docker, Caddy, HTTPS) depuis le 2026-10-30,
  après le Pi puis le Mac de l'utilisateur. Firmware Miniserver 17.1.7.27.
- Accès externe (URL DynDNS Loxone) **entièrement fonctionnel** : structure
  en HTTP simple + lecture des valeurs live via `protocol: "websocket"`
  (voir `loxone_ws_client.py` et la section dédiée ci-dessous). Validé en
  réel : 356/356 points reçus en ~2s sur un miniserver client distant. Le
  protocole HTTP simple (`/jdev/sps/io/<uuid>`) reste 404 à distance (par
  design côté Loxone) mais ce n'est plus un problème : le protocole
  Websocket chiffré (dépendance optionnelle `pyloxone-api`) le remplace
  pour tout miniserver accédé à distance.

## Conventions du projet

- **Langue** : tout le code (commentaires, docstrings), les messages de log,
  l'UI et la doc sont en français. Rester cohérent.
- **Vocabulaire** (2026-12-01, demande de l'utilisateur) : dans tout texte
  visible (page, classeur, CSV, alertes), une ligne du décompte est une
  **zone**, jamais un « lot » (appartement, commerce, bureau, Communs, PAC,
  Salles Communes, Wallbox : le mot vaut pour tous les sites). Quand une
  règle ne vaut que pour certaines zones (location des compteurs), nommer
  les exceptions plutôt qu'inventer un second mot. Les commentaires du
  code et les sections datées de ce fichier disent encore « lot ».
- **Secrets** : jamais de mot de passe en clair dans `config.yaml`. Toujours
  `${NOM_VAR}` avec la vraie valeur dans `.env` (gitignored). `config.py`
  valide au chargement qu'il ne reste pas d'accolade résiduelle après
  substitution (`_validate_no_leftover_placeholders`) — un bug réel déjà
  rencontré (accolade en trop dans `.env` → 401 mystérieux).
- **SQLite** : WAL + `synchronous=NORMAL`, downsampling horaire automatique
  après `raw_retention_days`, checkpoint WAL quotidien, VACUUM seulement
  manuel/mensuel (`scripts/vacuum_db.py`). Conçu à l'origine pour ménager la
  carte SD du Pi (contrainte disparue depuis le passage à un PC Ubuntu
  Server, voir cible de déploiement ci-dessus) — le design est gardé tel
  quel car il reste pertinent pour la taille de la base à long terme (des
  années d'historique sur 3 sites), pas par nécessité matérielle.
- **Migrations DB** : toute évolution du schéma `series_meta`/`readings`
  passe par `db._migrate_schema()` (ALTER TABLE idempotent), jamais par un
  DROP/recreate — la base de prod a de l'historique réel à préserver, quel
  que soit le matériel qui l'héberge.
- **Dépendances** : plus de contrainte RAM/CPU forte (voir cible de
  déploiement ci-dessus), mais rester raisonnable reste une bonne pratique
  pour un projet Python solo — Flask + requests + PyYAML + python-dotenv
  suffisent jusqu'ici. Un ajout de dépendance (framework frontend avec
  build step, ORM, etc.) est désormais une question de simplicité de
  maintenance, plus une question de ressources matérielles.
- **Config alternative** : `app.py` accepte un chemin de config en argument
  CLI (`python app.py config.demo.yaml`), utilisé pour les configs de
  test/démo sans toucher à la prod (`config.yaml`).

## Fichiers de config

Exactement 2 configs utilisables + 1 template (voir "Nettoyage des configs"
plus bas pour l'historique -- il y en avait 4 avant le 2026-09-24) :

- `config.yaml` (gitignored, jamais commité) — **production**, les 3 sites
  clients réels (MS-Arlopi, MS-PPE-Horizon, MS-PPE-Sequoia), accédés en
  websocket via URL DynDNS Loxone.
- `config.demo.yaml` (commité -- pas de secret réel dedans) +
  `scripts/seed_demo_data.py` — génère une base synthétique mais réaliste
  (3 appartements, tous les types de ressource, 14 jours d'historique) pour
  valider le dashboard **sans dépendre d'un accès Loxone réel**. Utile pour
  isoler un bug d'affichage d'un bug de connexion.
- `config.example.yaml` (commité) — template unique pour créer un nouveau
  `config.yaml` (`cp config.example.yaml config.yaml`), documente les deux
  styles de connexion (miniserver LAN en HTTP simple, miniserver distant en
  websocket).

## Piège d'environnement important (sessions Claude/Cowork)

Quand ce dépôt est édité via le pont device-bridge d'une session Claude
distante (et non depuis un Terminal natif sur cette machine) : **le mode WAL
de SQLite échoue avec "disk I/O error"** sur ce point de montage. Toute
commande qui ouvre une nouvelle connexion SQLite en écriture (seed, migration,
tests qui créent une base) doit donc être validée dans un environnement avec
accès disque natif (ex: le sandbox cloud de la session), puis **exécutée par
l'utilisateur lui-même dans son propre Terminal** sur cette machine — pas via
l'outil `device_bash` de la session. Les éditions de fichiers texte
(code, config, docs) via `device_bash` fonctionnent normalement, seule
l'ouverture d'une base SQLite WAL pose problème.

Autre limite : `device_bash` ne peut pas supprimer de fichiers par défaut
(permission désactivée) — déplacer dans `_to_delete/` (gitignored) plutôt que
`rm`.

## Synthèse de l'historique (août → 24 septembre 2026)

Les sections datées d'avant le 2026-09-25 ont été condensées ici le
2026-10-15 : ne restent que les faits établis, les décisions prises avec
l'utilisateur et les pièges à ne pas refaire. Le récit complet (étapes
intermédiaires, détail des validations) reste dans l'historique git de ce
fichier (`git show efa272e:CLAUDE.md`). Les sections à partir du
2026-09-25, plus bas, sont intactes et font foi en cas de contradiction
avec cette synthèse. Quand le backlog ou une section récente renvoie à une
ancienne section par son titre daté (« Topologie MS-PPE-Sequoia »,
« Authentification backend »...), le contenu est dans la sous-section
thématique correspondante ci-dessous.

### Accès distant Loxone (DynDNS Cloud) — résolu

- `/jdev/sps/io/<uuid>` (lecture d'un point) renvoie **404 à travers le
  relais « Remote Connect »**, en HTTP comme en commande websocket chiffrée.
  C'est voulu par Loxone, pas un bug ni du rate-limiting.
- Ce qui marche : websocket chiffré + `jdev/sps/enablebinstatusupdate` ; le
  Miniserver pousse en moins de 2 s un burst de TOUTES les valeurs
  courantes. `loxone_ws_client.py` (dépendance optionnelle `pyloxone-api`,
  `requirements-websocket.txt`), activé par `protocol: "websocket"` dans la
  config du miniserver. Validé : 356/356 points sur MS-Arlopi.
- Les UUID des tables d'états Loxone sont au format **8-4-4-16 (3 tirets)**,
  pas le format standard à 4 tirets. Un filtre trop strict a déjà jeté tout
  le burst en silence.
- Des valeurs texte vides (flags `jLocked`) sont normales.
- `read_delay_seconds` (défaut 0) reste dans le code, inoffensif.
- Usage : valider un miniserver client avant de se déplacer, avec
  `scripts/diagnose_websocket.py <config> <miniserver> [secondes]`.
  `scripts/debug_ws_raw.py` / `debug_ws_listen.py` : debug bas niveau.
- Le port distant change : voir « Dashboard aperçu, relevés, port Cloud
  DNS » (2026-09-25).

### Historique « Statistics » du Miniserver

- Le poller ne lit que la valeur à l'instant T, depuis son démarrage. Le
  passé vient de la fonction Statistics de Loxone (opt-in par point dans
  Loxone Config, stockée sur la carte SD du Miniserver).
- `jdev/sps/getStatisticInfo/<uuid>` puis
  `jdev/sps/getStatistic/<uuid>/{raw|diff}/<de>/<à>/...` en HTTP Basic
  **fonctionnent à travers le relais distant** (contrairement à la lecture
  live). `activeSince` est un epoch Unix standard (pas l'epoch Loxone 2009).
  Réponse binaire : Uint32 ts (Unix UTC) + Float64 valeur, little-endian,
  résolution à peu près horaire.
- `statisticV2` est **à la racine du contrôle** dans `LoxAPP3.json`, pas
  sous `details` (erreur faite deux fois : détection à 0 point).
- `scripts/backfill_statistics.py` importe l'historique dans
  `readings_hourly` sans jamais écraser une heure écrite par le poller
  (`db.upsert_hourly_batch`, `ON CONFLICT DO NOTHING`). Options `--dry-run`
  et `--since YYYY-MM-DD`.
- Seuls les états `actual`, `total` et `totalNeg` ont un historique.
  `totalDay/Week/Month/Year` et les états EFM (`Gpwr`, `Ppwr`, `Spwr`,
  `selfConsumption`) n'en ont pas.
- LoxBerry / Stats4Lox s'appuient sur ce même mécanisme : rien à y gagner.
- `scripts/check_statistics.py`, `fetch_statistics_sample.py` : diagnostics.

### Lecture des consommations : une seule méthode

- **Consommation = relevé de fin − relevé de début sur `total`/`totalNeg`**
  (`billing.reading_delta`). Jamais une somme de deltas, jamais les
  `totalX` du Miniserver : écart mesuré de 13,5 % sur App 1 Grid d'Arlopi
  (142,42 kWh contre 161,60) à cause de bornes et de ruptures différentes.
  Le dashboard et `/decompte` utilisent tous deux cette méthode.
- Seuil de rupture de compteur : `billing.min_drop_for_resource_type()`,
  0,5 pour l'énergie (kWh), 0,05 pour l'eau (m³). Il part de
  `resource_type` (préfixe `eau_`), pas de `unit`, souvent vide sur les
  compteurs d'eau réels.
- `GET /api/series/<id>/range?from=<epoch>&to=<epoch>` renvoie la forme de
  `reading_delta` (type TS `ReadingDelta` dans `shared/types/series.ts`).
- Bornes de période en **Europe/Zurich** : `billing.period_bounds` côté
  Python, `frontend/shared/periods.ts` côté client (calcul DST-safe sans
  bibliothèque, semaine commençant le lundi). `db.query_daily_last` reste
  en jours UTC (MAX de l'index par jour), utilisé pour des séries
  journalières.
- `db.query_latest()` (dernière valeur sans scanner l'historique) et
  `db.query_value_at()` (dernier relevé à une date, requête indexée).
- Unité par état (kW pour `actual`, kWh pour `total`) lue dans
  `statisticV2` : `loxone_client._extract_statistic_output_units()`.

### Les trois sites — topologie établie empiriquement, ne pas re-supposer

Les mêmes noms de séries ne mesurent pas la même chose d'un site à l'autre.

**MS-Arlopi** (3 appartements, Commerce, Rez Jardin, Communs ; compteurs
EFM `1f90...` posés en octobre 2025) :

- `<Zone> Grid (total)` = énergie achetée au réseau par la zone (identique
  à `Gpwr` de l'EFM, jamais négative).
- `<Zone> Solaire (total)` = solaire **autoconsommé** par la zone (identique
  à `Ppwr`, et son cumul égale `selfConsumption` de l'EFM).
- **Consommation facturable d'une zone = Grid + Solaire**, à deux prix.
- `Appartement N / Commerce / Rez jardin (total)` = compteur plus ancien
  (UUID `1eb6...`), de périmètre différent. Contrôle seulement, jamais
  facturé.
- `Réseau (total/totalNeg)` du bâtiment est posé au raccordement de
  l'onduleur, pas sur l'alimentation des zones : non comparable, non
  utilisé. Injection = production − autoconsommation.
- Novembre 2025 → juillet 2026 : 9 mois, 6 zones facturables. Octobre 2025
  (pose des compteurs) est incomplet.
- `Chauffage App 2` et `Chauffage App 3` sont figés depuis des mois.

**MS-PPE-Horizon** (17 zones) :

- Points nommés « Compteur <zone> <n> » (`Compteur Appartement 1`,
  `Compteur Bureau 17`). Un seul compteur par lot, **consommation totale
  non scindée** : `resource_type="energie_consommee"` est correct. EFM et
  PV au niveau du bâtiment seulement.

**MS-PPE-Sequoia** (21 lots App 01 à 43, Communs, Salles Communes, Wallbox) :

- Les séries `App XX Grid` / `App XX Solaire` (catégorie Loxone
  « Répartition Solaire ») sont **inexploitables** : valeurs calculées par
  un bloc qui répartit la production BRUTE au lieu de l'autoconsommation.
  Les kWh réinjectés sont redistribués aux lots et atterrissent sur
  « Grid ». Chiffres à jour dans « Erreur de calcul dans Loxone Config »
  (2026-10-02). La clé de répartition entre lots, elle, est juste ; le
  bloc est correct la nuit et sans réinjection.
- L'installateur a annoncé une correction le 2026-09-10. Elle ne réécrit
  pas les Statistics déjà enregistrées.
- **`Appartement N` = la consommation réelle du lot**, c'est le compteur de
  facturation (rôle inversé par rapport à Arlopi).
- Les compteurs de bâtiment (`Réseau Général Oiken` total/totalNeg,
  production) sont sur l'alimentation réelle : le bilan
  `import + production − injection` boucle avec la somme des compteurs de
  consommation.
- `PAC déjà mesuré` et `Boiler ecs mesuré aussi ?` sont inclus dans
  `Communs` : ne pas les additionner.
- Les « pertes » de 6 à 8 % étaient `Salles Communes`, consommateur réel
  oublié. Avec lui le bouclage passe à −0,6 %. Aucun compteur en panne.
- Historique : électricité depuis le 01.12.2025, eau le 28.12, chaleur le
  29.12. Premier mois complet pour tous les types : **janvier 2026**.
- Zone fantôme `APP100` (points de buanderie), pas un logement.
- 4 sorties s'appellent `Sol` au lieu de `Solaire` (`Communs Sol`,
  `App 13/21/32 Sol`), d'où un classement en `energie_consommee`.
- Config : variables `${LOXONE_PROD_SEQUOIA_*}` dans `.env`, distinctes de
  `${LOXONE_PROD_*}` (un 401 est déjà venu de là).

**Classification** (`classification.py`, un seul jeu de règles pour tous
les sites) : `DEFAULT_APARTMENT_PATTERN` reconnaît `APPxx`, « Commerce »,
« Rez Jardin », « Commun(s) », « Bureau <n> ». La règle de repli eau est
`\beau\b` / `\bwater\b` : sans frontière de mot, « Bur**eau** » était
classé en eau froide. Une reclassification automatique se fait au poll
suivant, sauf sur les séries marquées manuelles.

### Multi-site (2026-09-02)

- Le miniserver est le **premier niveau de regroupement** partout. Deux
  sites peuvent avoir un « App 1 » : ne jamais grouper par `apartment` seul.
  Côté client, clé composite `zoneKey` / `parseZoneKey` / `matchesZone`
  (`shared/format.ts`).
- `/decompte` : sélecteur de site qui scope toute la page, choix gardé en
  `localStorage`, masqué s'il n'y a qu'un site. Libellé = nom brut du
  miniserver.
- `GET /api/miniservers` ; `/api/decompte` et `/api/tarifs` prennent
  `miniserver`, validé par `_resolve_miniserver`, et filtrent les séries
  AVANT d'appeler `billing.*` (qui reste « un site à la fois »).
- Table `tarifs` scopée par site, `UNIQUE(miniserver, valid_from)`. Sa
  migration (rename + recreate + copy) est la seule exception documentée à
  la règle « jamais de DROP/recreate ».
- `scripts/export_mesures_xlsx.py --miniserver` requis dès qu'il y a
  plusieurs sites.

### Décompte de charges : `billing.py` et `repartition.py`

**Décisions prises avec l'utilisateur, à ne pas redéfaire seul** :

- Découpage **mensuel** (le bimestriel a été abandonné).
- Arlopi facturé sur Grid + Solaire ; le compteur `Appartement N` en
  contrôle.
- Les Communs restent une ligne séparée, non répartie.
- Tarifs en base avec date de prise d'effet (prix kWh réseau + prix kWh
  solaire + TVA pré-remplie à 8,1 %, non confirmée ; pas d'abonnement fixe).
  La table et les routes `/api/tarifs` existent toujours ; le panneau a été
  retiré de la page le 2026-09-25.
- L'onglet « Énergie » d'origine était réservé au split réseau/solaire
  (Arlopi). Il a été supprimé le 2026-09-25.

**Les deux taux, à ne jamais confondre** (déjà inversés une fois) :

- Taux d'**autoproduction** = solaire autoconsommé / consommation. Monte en
  été. C'est l'indicateur mis en avant.
- Taux d'**autoconsommation** = solaire autoconsommé / production. Baisse
  en été. À n'afficher qu'avec son explication.
- `tests/test_billing.py` fige la distinction.

**`repartition.py`, modèle RCP reconstruit heure par heure** :
`part_solaire = (production − injection) / (import + production −
injection)`, appliquée à la consommation mesurée du lot.

- `réseau + solaire = consommation mesurée`, exactement : le total reste le
  relevé de compteur, seule la proportion vient de l'agrégation horaire.
  Arrondir à la précision affichée AVANT de déduire la part réseau.
- `evaluer_site` choisit seul la source, et l'ordre compte :
  1. Le bilan d'abord, à deux niveaux (depuis le 2026-10-28) : le site doit
     être comparable (`comparabilite_site`, au moins 2/3 des mois bouclent)
     ET la période elle-même doit boucler. Sinon (Arlopi : 3 mois sur 18,
     compteur à l'onduleur) l'audit est **non testable** et rien n'est
     recalculé.
  2. `audit_series_loxone` ensuite, si le bilan boucle. S'il condamne les
     séries (Sequoia), répartition recalculée.
  3. Sinon on garde les séries du Miniserver, avec
     `confiance_verifiee=False` si le bilan n'a pas permis de vérifier.
- Seuil `BILAN_TOLERANCE_PCT = 15`.
- **Limite corrigée le 2026-10-28** (point 3 de l'utilisateur) : la
  comparabilité se jugeait sur un pourcentage agrégé sur toute la fenêtre,
  où les saisons se compensaient (Arlopi : +7,5 % sur janvier-mai, donc
  « exploitable » à tort). Voir « Comparabilité jugée mois par mois ».
- `billing.CONTROLE_EXCLUDE_RE` exclut `chauffage`, `c[ch]aleur` (la
  coquille « Ccaleur » de l'App 34 est réelle), `cenergie`, `nrmachine` :
  sinon le compteur de contrôle d'un lot de Sequoia était son compteur de
  chaleur.

**Exports** :

- Le décompte s'exporte depuis `/decompte` (Excel + CSV, un mois ou des
  dates libres). L'ancien CLI `scripts/export_appartement.py` a été
  supprimé le 2026-10-28 (voir « Décompte sur des dates libres »).
- `scripts/audit_repartition.py` : dossier de preuve pour l'installateur
  (`docs/Anomalie repartition solaire <site> ...xlsx`), bâti sur les heures
  où l'index d'achat du bâtiment ne bouge pas, donc sans aucun modèle de
  notre part.
- Pièges déjà rencontrés dans ces scripts (les deux premiers dans l'ancien
  CLI, toujours valables pour tout export par compteur) :
  - la clé d'un compteur est `<rôle>:<series_id>`, pas le nom de la règle
    (trois compteurs de chaleur des communs s'écrasaient : 484 kWh au lieu
    de 3 495,25) ;
  - écarter les compteurs de contrôle muets APRÈS la promotion du compteur
    du lot en poste facturable, pas avant ;
  - l'inventaire des consommateurs n'est pas `resolve_zones` (un compteur
    par zone, `Salles Communes` perdu) mais `resolve_consommateurs()` :
    tous les compteurs de la catégorie « Energie » sauf les doublons
    signalés dans le nom (`DOUBLON_RE`) ;
  - filtrer sur la couverture des données (≥ 95 % de la période), pas
    exiger tous les compteurs à chaque heure (`M1-M6 Zähler` et la Wallbox
    n'existent que depuis peu).

**Zones particulières de Sequoia (décisions de l'utilisateur)** :

- **Salles Communes** : ligne à part. Le compteur de chaleur de la salle
  de réunion suit ; ceux du séjour et de la cuisine restent aux Communs.
  Mise en œuvre par reclassification en base
  (`db.set_series_classification(..., apartment="SALLESCOMMUNES")`, donc
  `apartment_manual=1`, 21 séries) + `billing.ZONE_LABEL_OVERRIDES`.
- **Buanderie** : colonnes kWh et cycles par appartement
  (`CEnergieAppXX` / `CNrMachineAppXX`), déduites des Communs depuis le
  2026-12-01 (voir « Buanderie déduite des Communs »). Valable
  seulement depuis le **17.07.2026** (`BUANDERIE_VALID_FROM`) ; avant,
  CEnergie incrémentait tous les lots avec 0 cycle. `M1` à `M6 Zähler`
  restent hors décompte.
- **Wallbox** : ligne à part (`apartment="WALLBOX"`, manuel, 12 états du
  compteur `Wallbox Energizähler`, UUID `204c74ad-02fe-30ba`). Série de
  facturation : `Wallbox Energizähler (total)`, à 0 kWh depuis le
  04.03.2026 (`WALLBOX_VALID_FROM`). `Wallbox 22kW 32A Tree (total)` (mal
  classé `eau_froide`), le `totalNeg` et le `NFC Code Touch` ne sont pas
  utilisés. Pas de répartition par appartement possible.

### Frontend : Vue 3, une seule SPA

**Choix figé avec l'utilisateur (2026-09-23), à ne pas rouvrir sans
élément nouveau** :

- Flask/Python reste l'unique backend. Le client Loxone et le moteur de
  facturation ne se réécrivent pas.
- Frontend **Vue 3 + Vite + TypeScript + Tailwind** (l'utilisateur les
  connaît). Rendu en Tailwind pur, pas de dark mode.
- **Le frontend ne recalcule jamais de logique métier** (facturation,
  répartition, classification) : il consomme les API JSON.
- Export Excel côté serveur (`openpyxl`), par une route Flask.
- Chart.js en dépendance npm (`chart.js` + `vue-chartjs`,
  `Chart.register(...registerables)` dans `main.ts`).
- **DaisyUI** (2026-11-24, demande de l'utilisateur) : seulement
  `skeleton` et `loading` (`@plugin "daisyui" { include: skeleton,
  loading; }` dans `style.css`, thème `light` seul). N'en inclure
  d'autres qu'en vérifiant les collisions : `collapse`, `list`, `table`
  sont déjà des classes Tailwind utilisées. `shared/components/Chargement.vue`
  = spinner + texte. Squelettes au premier chargement de Graphiques
  (tuiles, courbe, historique), Matériels, Communication, Décompte (et
  pendant un calcul sur dates libres), Paramètres ; spinners sur
  Actualiser, les téléchargements et la connexion.

**Structure** (depuis la fusion du 2026-09-24 ; avant, trois builds
indépendants servis par Flask depuis `static/*-app/`, supprimés) :

```
frontend/
  index.html, vite.config.ts, package.json
  src/
    main.ts, App.vue, router.ts, style.css
    pages/{dashboard,admin,decompte,auth}/
  shared/          format.ts, charts.ts, periods.ts, ranges.ts, config.ts,
                   auth.ts, types/, api/{http,series,health}.ts,
                   composables/, components/
```

- `vue-router` en `createWebHistory()` : la prod devra servir `index.html`
  sur toute route inconnue (fallback SPA).
- Alias `@shared/*` (`tsconfig.app.json`, qui inclut aussi
  `shared/**/*.vue`).
- Build dans `frontend/dist/`, `base: '/'`. Proxy dev `/api` + `/health`
  vers Flask, cible dans `VITE_API_PROXY_TARGET` (`frontend/.env.local`,
  gitignored ; celui de l'utilisateur ne pointe pas sur le port de la démo).
- `shared/api/series.ts::loadAllSeries` met `/api/series` en cache mémoire
  pour la durée de la page. `shared/config.ts::loadResourceTypeLabels`
  lit `GET /api/resource-types`.
- `compareApartments` (`shared/format.ts`) est la seule source du tri
  naturel des appartements.
- Backend : plus aucune page ni template, `/`, `/admin`, `/decompte`
  répondent 404 côté Flask.

**Page `/admin`** : `EditableRow` garde un état d'édition local, envoyé
seulement au clic sur Enregistrer. Le bouton ↺ ne fait que remettre les
flags manuels à 0 : la valeur affichée ne change qu'au poll suivant.

**Mode avancé du dashboard** (ex-Explorer, masqué depuis le 2026-10-02) :
`Sidebar.vue` → `SidebarGroupList.vue` → `SeriesCheckboxList.vue`, avec
`isSelected` / `onToggle` en provide/inject. La sélection vit dans
`useExplorerSelection.ts`, possédé par `DashboardPage.vue`, et survit à la
bascule appartement/pièce. Le `Map` réactif est muté en place : il faut un
`watch` profond. Les onglets sont montés en `v-show`, donc tous présents
dans le DOM.

### Authentification et rôles (2026-09-24)

- `auth.py` (Flask-Login) : un accès non authentifié répond
  `{"error": "unauthorized"}` en 401, jamais une redirection.
  `app.secret_key` vient de `SECRET_KEY` dans `.env` ; l'app refuse de
  démarrer sans.
- `POST /api/login`, `POST /api/logout`, `GET /api/me` (sans
  `@login_required` : un 401 y est la réponse normale d'un visiteur). Les
  trois renvoient `{username, role, miniservers}`. `/health` reste public.
- **Rôles, décidés avec l'utilisateur** : `admin` voit et modifie tous les
  sites ; `user` est en lecture seule sur les sites qui lui sont accordés,
  possiblement plusieurs (table `user_miniservers`).
- `app.py` : `_allowed_miniservers()` (sites configurés ∩ accordés),
  `admin_required` (403 si connecté mais pas admin),
  `_check_series_access()` pour les routes par série,
  `_resolve_miniserver()` qui distingue 400 (site inexistant) et 403 (non
  accordé). `POST /api/tarifs` partage sa route avec GET : contrôle de rôle
  inline.
- `db.py` : la migration de `users.role` met `'admin'` sur les comptes
  existants, `'user'` étant le défaut des nouveaux. `create_user()` reçoit
  toujours `role` explicitement.
- Supprimer un compte coupe immédiatement sa session en cours.
- Frontend : `shared/auth.ts` (`authState`, pas de store), garde de route
  avec `/login?redirect=`, route `/admin` en `meta.adminOnly`. Dans
  `shared/api/http.ts`, un handler global redirige vers `/login` sur tout
  401, sauf avec `skipAuthRedirect` (`/api/me`, `/api/login`).
- Comptes en CLI uniquement, `scripts/create_admin_user.py config.yaml` :
  création interactive, `--list`, `--delete USER`, `--grant USER SITE`,
  `--revoke USER SITE`, `--set-role USER ROLE`.
- **Piège de cette machine** : Python est lié à LibreSSL, `hashlib.scrypt`
  n'existe pas. Hasher avec `method="pbkdf2:sha256"`.
- Python 3.9 : `from __future__ import annotations` obligatoire dès qu'on
  écrit `dict | None`.
- CORS non ajouté, volontairement : la cible est un reverse proxy unique.
- Compte de test de la démo : `demo` / `demo123` (`config.demo.yaml`).

### Nettoyage des configs et de la structure du backend (2026-09-24)

- **Nettoyage des configs** : `config.yaml` est l'ancien
  `config.external.yaml` (3 sites clients). L'ancien site local « maison »
  est abandonné. Un seul template, `config.example.yaml`.
- La base de prod `data/loxone_externe_test.db` a été renommée
  `data/loxone.db`, empreinte identique avant et après.
- **Nettoyage de la structure du backend** : tout le Python, ses scripts,
  tests, configs, `.env` et `data/` sont sous `backend/`. `.venv` reste à
  la racine (décision de l'utilisateur). Scripts et tests trouvent les
  modules par `sys.path.insert(0, parent.parent)`.
- **Déplacer ou renommer la base demande d'arrêter `app.py`** : Flask ouvre
  une nouvelle connexion SQLite à chaque requête sur un chemin relatif, et
  SQLite crée en silence un fichier vide s'il ne le trouve pas.
- `backend/scripts/loxone-collector.service` (systemd, `User=pi`) a été
  supprimé le 2026-10-30 : la cible est un VPS avec Docker.

### Leçons de validation

- Sans navigateur piloté, valider en Playwright headless contre le vrai
  Flask de démo, avec une vraie interaction (round-trip), pas un simple
  chargement. Aucune de ces pages n'a eu de relecture visuelle humaine
  pendant la migration ; le responsive mobile n'a pas été testé.
- Après un changement de `outDir` / `base` / `root`, vérifier l'emplacement
  et la date du fichier produit : un build écrit ailleurs laisse l'ancien
  bundle en place, et la page « marche » en testant du code périmé.
- Pour tester une session expirée, déclencher une requête non mise en
  cache (`/api/series/<id>/data`), pas `/api/series`.
- Avec `curl`, un test de logout a besoin de `-c` en plus de `-b`.
- Un test de contrôle d'accès doit porter sur une vraie série du site, pas
  sur un site fictif.
- Nettoyer ce qu'un test écrit dans `data/demo.db` (tarifs,
  classifications, comptes), par identifiant vérifié.
- `app.py` ne lit config et code qu'au démarrage : tout changement Python
  ou de config demande un redémarrage.
- `scripts/seed_demo_data.py` reproduit la sémantique réelle (`actual` et
  `total` historisés sur 60 jours, « Solaire » d'une zone = autoconsommé,
  « Solaire » du bâtiment = production, compteur de contrôle par zone).

## Tâches à faire (backlog consolidé) — mis à jour 2026-09-25

Liste vivante, tenue à jour comme "Prochaine étape prévue"/"Commandes
utiles" (contrairement aux sections datées ci-dessus, qui ne sont jamais
réécrites) -- regroupe tout ce qui était jusqu'ici éparpillé en notes
"reste à faire"/"pas encore fait" dans les sections historiques. Cocher/
retirer une ligne d'ici quand elle est faite, plutôt que de laisser
plusieurs endroits du fichier se contredire sur ce qui reste à faire.

### Prochaine fonctionnalité

- **Décompte RCP simplifié** (`/decompte`) -- fait (2026-09-28). Le calcul
  passe par `evaluer_site`. Sequoia : parts recalculées sur le compteur du
  lot ; la page le dit. Août 2026 vérifié contre `export_appartement.py`
  (25 zones, mêmes kWh : 1 011,09 réseau + 3 102,03 solaire = 4 113,12 de
  consommation, production 6 016,04, écart de bilan +0,16 %). Le compteur
  de production sur une fenêtre passée est celui qui a des heures
  (« Production Solaire » jusqu'au 2026-09-09 ; « Solaire (total) » seulement
  depuis le 2026-09-24). Pas de PDF : l'export est Excel + CSV des kWh.
- Compteurs `Chauffage App 2` (4167) et `Chauffage App 3` (2896) figés
  depuis des mois (voir "Page de décompte de charges", 2026-08-28) -- hors
  périmètre du décompte électrique actuel, à signaler seulement si le
  chauffage doit être facturé un jour.

### Phase 2 : page Paramètres (2026-11-06)

Prix par type d'énergie, TVA, clé PAC (coût de la PAC réparti entre
chauffage et eau chaude, ex. 80/20, puis au prorata des kWh th et des m³),
location des compteurs, factures du fournisseur, saisis dans une page
admin. Modèle de calcul tiré du tableau du client
(`docs/tableau-exemple.xlsx`, Sequoia janv.-mai 2026). Décisions du
2026-11-09 : prix réseau **fixe** et paramétrable (pas le prix moyen de
la facture) ; les erreurs du tableau sont **corrigées, pas reprises**
(Communs et parts réseau / solaire selon le calcul de l'application) ;
Sequoia : réseau 0,25, solaire 0,17 CHF/kWh ; buanderie = 2,20 CHF par
cycle (sans TVA) + kWh au prix réseau (ses kWh déduits des
Communs depuis le 2026-12-01) ; pas de TVA sur le solaire sauf paramètre
`tva_solaire` (mélange voulu) ; bornes sans calcul (Wallbox déjà dans
le compteur du lot) ; Communs dans le décompte quel que soit le payeur ;
location de compteurs = forfait facultatif, lots seulement ; frais accessoires
saisis à la main, sans calcul ; **pas de factures du fournisseur** avant plusieurs versions.
Analyse, options et questions ouvertes :
`docs/plan-page-parametres.md`, document de travail à compléter au fil
des décisions. Décisions du 2026-11-24 : prix HT ; location au prorata
des jours ; locataires hors phase ; montants dans Excel seulement ;
décompte figé reporté (avertir si une valeur prend effet dans le
passé) ; TVA globale surchargeable par site ; **le `user` est le
responsable de son site et modifie les paramètres et frais de ses sites**
(l'admin = le développeur, qui supervise ; valeurs globales à l'admin).
**Coût de la chaleur = compteur de la PAC seul**, réparti chauffage / eau
chaude ; les Communs (ascenseur, éclairage) restent de l'électricité.
**Site de référence : La Calbasse** (site en ordre), pas Sequoia ni le
tableau du client (dont la ligne « PAC » est en fait tout le compteur
`Communs`). Plan d'implémentation en 6 étapes au § 11, développé et
validé sur La Calbasse avant les autres sites.

Avancement :

- Étape 1 (fait) : tables `parametres` (versions datées, site `''` =
  global, créée par `db._creer_parametres` qui recopie `tarifs` une seule
  fois) et `frais_accessoires` ; `services/parametres.py` (catalogue,
  validation, `valeurs_au`, `parametres_periode`, `ajouter_frais`).
- Étape 2 (fait) : `api/routes/parametres.py` (`/api/parametres`,
  `/catalogue`, `/api/frais`) ; `access.peut_modifier_parametres` : un
  `user` modifie les paramètres et frais de ses sites (seule exception à
  sa lecture seule), l'admin seul les valeurs globales. `/api/tarifs` est
  laissé tel quel jusqu'à l'étape 4 (le décompte lit encore `tarifs`).
- Étape 3 (fait) : `services/billing/chiffrage.py` (pas `montants.py` :
  `billing.montants` est déjà une fonction réexportée qui masquerait le
  module), sans accès à la base. `entrees_du_decompte` (payload →
  quantités), `calculer_montants` (électricité, location au prorata des
  lots, coût PAC → clé chauffage / eau chaude → prorata avec reste
  d'arrondi à la plus grosse quantité, buanderie, frais, récapitulatif
  sans ligne PAC), `fraction_annee`, `repartir`. Arrondi au centime demi
  supérieur (`Decimal`). Cas de référence La Calbasse dans
  `tests/test_chiffrage.py`, montants calculés à la main.
- Étape 4 (fait, exports) : **décision de l'utilisateur du 2026-11-24 :
  le classeur contient les montants calculés par l'application, plus de
  formules ni de cases jaunes** ; pour corriger un prix, on le change dans
  la page Paramètres et on réexporte. La route d'export ajoute
  `payload["chiffrage"][cle]` (`du`, `au`, `parametres`, `montants`),
  calculé sur tout l'immeuble (`restreindre_a_zone` filtre ensuite).
  Classeur : onglet **Récapitulatif** en premier ; Électricité avec les
  paramètres appliqués en lecture seule (« depuis le … ») et Solaire HT,
  Réseau HT, Location HT (si paramétrée), TVA, TTC ; la ligne PAC porte le
  coût de la chaleur ; Chauffage / Eau chaude : coût du poste, clé, relevés
  puis tableau « Répartition » par zone ; Buanderie avec ses montants ;
  Frais supplémentaires = frais saisis. CSV : section Récapitulatif.
  **Calcul de la PAC** (2026-11-26, demande de l'utilisateur : l'admin
  doit pouvoir refaire le calcul) : petit tableau sous le tableau de
  l'onglet Électricité (et section du CSV juste après Électricité) :
  PAC solaire et PAC réseau (kWh × prix), PAC total = coût de la chaleur,
  Chauffage (clé, kWh th totaux) et Eau chaude (m³ totaux) avec leur
  coût et le CHF TTC par kWh th / par m³, puis Chauffage + eau chaude.
  Rien sur la PAC dans le Récapitulatif (pas de ligne : double compte).
  `exports/decompte.calcul_pac`, absent pour le décompte d'une seule zone.
  Sequoia, octobre : 248,87 = 199,09 + 49,78 ; 0,0577 CHF/kWh th,
  2,6041 CHF/m³. Le
  site de test « Ref » a des paramètres depuis le 01.01.2026 ; la
  référence a changé (montants, récapitulatif), pas les kWh.
- Nettoyage (fait) : `/api/tarifs` (GET, POST, DELETE) retiré, avec
  `db.list_tarifs` / `upsert_tarif` / `delete_tarif`, `billing.tarif_for`,
  l'ancienne fonction `billing.montants` et le paramètre `tarifs` de
  `compute_decompte` et `historique_mensuel` ; `/api/decompte` ne renvoie
  plus `tarifs`, ni `tarif` / `montants` par zone. Côté frontend :
  `fetchTarifs`, `saveTarif`, `deleteTarif` et les types `Tarif`,
  `Montants`. **La table `tarifs` reste en base** (jamais de DROP), lue
  une seule fois par `db._creer_parametres`. Les sections plus anciennes
  qui citent `/api/tarifs` ou « le seul moyen de saisir les prix » sont
  dépassées : les prix se saisissent dans `parametres`.
- Analyse du 2026-11-24 contre le tableau du client (Sequoia, janv.-mai
  2026, prix du tableau ramenés en HT, compteur `Communs` pris comme PAC
  comme le tableau) : électricité de chaque lot identique à 2 centimes
  près, mêmes kWh th et m³ ; les écarts de total (7 179,12 contre
  6 366,37 pour les lots) sont tous expliqués par les corrections
  décidées et par la part de chaleur des Communs et Salles Communes.
  **Décision de l'utilisateur (2026-11-24) : les compteurs de chaleur des
  Salles Communes (et des Communs) prennent aussi leur part du coût de la
  PAC**, contrairement au tableau (lots seulement) ; c'est déjà le calcul.
- Étape 5 (fait) : page `/parametres` (`frontend/src/pages/parametres/`),
  lien « Paramètres » dans Outils, ouverte à tout compte (pas
  `adminOnly`). Une carte par thème du catalogue (Électricité et TVA,
  Pompe à chaleur, Location, Buanderie) + Frais accessoires ; par
  paramètre : valeur en vigueur et origine (« depuis le … », « valeur
  commune à tous les sites », « non renseigné »), « Nouvelle valeur » (date
  du jour par défaut, avertissement si la date est passée : « modifie les
  décomptes déjà produits »), historique, suppression en deux clics (pas de
  `confirm()`). Clé PAC : un champ, l'eau chaude en complément. Location :
  case « Aucune ». Onglet « Valeurs globales » pour l'admin seulement.
  `GET /api/parametres` renvoie aussi `zones` (pour le formulaire des
  frais). Messages d'erreur : celui du serveur pour un 400
  (`messageErreur`). Validé en navigateur headless contre la démo (admin
  et compte `user` temporaire, saisie invalide, rétroactivité, TVA
  globale héritée, location « Aucune », suppression, frais, mobile
  390 px sans débordement) ; `data/demo.db` restaurée ensuite. La démo
  n'a pas de Statistics : son décompte n'exporte rien (limite ancienne).
- Étape 6 (fait, 2026-11-24) : **Sequoia**, décision B du plan
  (§ 3.5 bis) : `PAC déjà mesuré` devient la zone `PAC`
  (`compteurs.PAC_DANS_COMMUNS_RE`) et il est **déduit des Communs**
  (`sources["controle"]["moins"]`, lu par `decompte._lecture_zone` et
  par `repartition.deltas_compteur` : bilan, audit, `split_zone`). Index
  affichés = ceux du compteur `Communs`, une alerte donne les kWh déduits.
  `Communs sans PAC` n'est pas lu (`COMMUNS_SANS_PAC_RE`) : il vaut
  exactement `Communs` − `PAC déjà mesuré` (écart 0,00 kWh vérifié du
  17.10 au 02.11) mais n'existe que depuis le 16.10.2026. Janv.-mai 2026
  (copie de la base) : PAC 8 100,60 kWh, Communs 10 950,91 (19 051,51
  avant), somme des 25 zones inchangée. Limite : en répartition
  « mesures du Miniserver » (jamais le cas de Sequoia aujourd'hui), la
  PAC n'aurait ni réseau ni solaire. Wallbox (§ 3.4 bis) : `Wallbox
  Energizähler` toujours à 0, le double comptage éventuel avec les lots
  reste invérifiable. Arlopy, Horizon : pas de PAC ; le message « Pas de
  compteur de PAC » doit disparaître (voir « Prochaine étape prévue »).

### Fonctionnalité demandée pour plus tard : liaison de compteurs

Demande de l'utilisateur (2026-10-27), « dans un deuxième temps » : un
moyen, dans l'interface, de **lier des compteurs** (déclarer qu'un
compteur est un sous-compteur d'un autre) et donc de contrôler ce qui
remonte comme ligne du décompte et ce qui est dilué dans un autre
compteur. Cas d'origine : la PAC de La Calbasse dans le Commun ; règles
codées en dur qu'elle remplacerait : `PAC déjà mesuré` / `Boiler ecs
mesuré aussi ?` de Sequoia, `DOUBLON_RE`, `PAC_BATIMENT_RE`,
`RESERVES_ZONES`. Probablement une table en base (comme les
classifications manuelles), éditable depuis `/admin`. Pas commencé.

### Déploiement

Fait le 2026-10-30 (VPS Docker, Caddy en reverse proxy unique, fallback
SPA, HTTPS : CORS inutile). Plan : `docs/plan-docker-vps.md`. Reste, voir
« Déploiement VPS — 2026-10-30 » : première sauvegarde et cron, test de
restauration, UptimeRobot, phase G (documentation).

### Dette technique : chauffage de La Calbasse en Wh (à retirer)

**À retirer une fois le décompte de novembre 2026 de La Calbasse
terminé** (décision de l'utilisateur, 2026-11-24) :
`billing/postes.CHAUFFAGE_EN_WH_JUSQU_AU`, `_wh_en_kwh`, `_assembler`,
`lire_chauffage` dans `compute_postes` (et le `None` qu'il peut renvoyer),
les constantes `CALBASSE_*`, `_sans_releve_depuis`, `_avant_calbasse`, et
les trois tests `test_chauffage_de_la_calbasse_en_wh_jusqu_au_20_novembre`,
`test_chauffage_de_la_calbasse_index_reconstitues`,
`test_chauffage_des_autres_sites_inchange`. Jusqu'au 20.11.2026 15:13:19,
les compteurs de chaleur de La Calbasse comptaient en Wh ; ils sont alors
repartis de 0, en kWh. Ce code divise les index d'avant par 1 000 et
additionne les deux morceaux au lieu d'y voir une rupture. Une fois
retiré, une période qui chevauche le 20.11 redevient « rupture de
compteur » (c'est voulu : plus personne ne la décomptera).

Index figés du 10.11 vers 9 h au 20.11 (entrée M-Bus passée de Wh à
kWh, baisse refusée par les blocs en mesure absolue ; confirmé par la
sauvegarde du Miniserver du 19.11, qui n'a rien de plus) : la fin du
morceau en Wh est l'**index M-Bus au redémarrage** (« écart index » du
relevé du 24.11, `docs/La_Calbasse_chauffage_novembre_2026.md`), pas
l'index figé. Index du 01.11 : APP36 = 24 (sur `actual`), APP41 = 254,4
et APP48 = 127,4 **estimés** (méthode dans le code), utilisables
seulement pour une période qui commence le 01.11 00:00. L'ancien
compteur d'APP48 (sans relevé après le 20.11) n'a plus de ligne. Une
période qui commence ou finit pendant le gel n'a pas de kWh. APP43 :
compteur M-Bus bloqué à 245 depuis le 10.11, signalé « à vérifier »
(22 kWh th comptés) ; l'utilisateur se renseigne (logement vide,
chauffage coupé ?). Sur la copie du 24.11, 01-23.11 : 6 109 kWh th.

### Dette technique (structure du code -- pas avant que l'utilisateur ne le redemande)

Décidé explicitement avec l'utilisateur (2026-09-24) : se concentrer sur le
fonctionnement d'abord, revenir sur la structure ensuite.

- **Découper `backend/app.py` en Blueprints Flask par feature**
  (`routes/auth.py`, `routes/series.py` -- aperçu/relevés/mode avancé
  --, `routes/decompte.py`, `routes/admin.py` -- classification). Pattern
  Flask standard, risque faible.
- `backend/db.py` (~650 lignes, tous les accesseurs SQLite -- séries,
  tarifs, users -- mélangés) : candidat plus faible pour un découpage par
  feature (disperserait une connexion SQLite unique et son schéma à
  travers plusieurs fichiers pour un gain moins net à cette taille de
  projet) -- à revisiter seulement s'il continue à grossir.
- `README.md` réécrit le 2026-10-28 (demande de l'utilisateur : simple) :
  rôle du projet, installation, lancement, démo, tests, scripts utiles,
  production. Le détail reste dans ce fichier. `frontend/README.md` est
  encore le modèle Vite d'origine.

### Terrain / installateur (hors code, à relancer si besoin)

- **MS-PPE-Sequoia** : 4 sorties du bloc de répartition solaire s'appellent
  `Sol` au lieu de `Solaire` (`Communs Sol`, `App 13/21/32 Sol`) -- les
  fait classer en `energie_consommee` au lieu de `energie_solaire` (voir
  "Topologie MS-PPE-Sequoia...", 2026-09-09). Sans impact fonctionnel
  (`repartition.py` ne dépend pas de ces séries pour recalculer), mais
  cosmétique à corriger côté Loxone Config si l'installateur y retourne.
  (Le vrai bug de répartition solaire de ce même chantier, lui, **a déjà
  été corrigé par l'installateur** le 2026-09-10 -- ne pas le re-signaler.)
- **Renommage des trois sites selon la convention de La Calbasse**
  (voir « Convention de nommage », 2026-10-26) : Arlopi, Horizon et
  Sequoia seront corrigés dans Loxone Config. Après chaque renommage,
  revoir les règles du code qui portent sur les anciens noms (la liste
  est dans cette section).
- **La Calbasse, bloc de répartition solaire** : `APPxx Réseau` /
  `Solaire` font un saut le 2026-10-26 vers 16 h (`App 47 Réseau`
  +10 551 kWh, `App 37 Solaire` +4 986 kWh en octobre). À signaler à
  l'installateur ; le décompte recalcule à partir de `APPxx`.
- ~~**Horizon en panne du 16.10 au 28.10.2026**~~ : revenu le 28.10 vers
  17 h 30, vérifié le 2026-10-29. Poll OK (57 séries), trou comblé :
  Statistics du décompte et `readings_hourly` complets du 16.10 à
  aujourd'hui (51 séries × 24 h par jour). Octobre : 17 lots relevés sur
  17, l'historique mensuel n'est plus « arrêté ». Reste le rôle de
  « Import Q125 » / « Compteur Général Oiken » (bilan qui ne boucle pas).
- **Sequoia, RCP de nouveau fausse depuis le 07.10.2026** (même section).

### Nettoyage mineur, non bloquant

- `_to_delete/` (gitignored, racine du dépôt) accumule des artefacts
  d'anciens nettoyages jamais purgés pour de bon (ancienne base "maison"
  + wal/shm, `config.external.yaml`, `test_probe.db(-journal)`,
  `git-index.lock-leftover`, `_update.zip` -- ~230 Ko au total, rien de
  volumineux mais à vider une fois confirmé qu'aucun de ces fichiers n'est
  plus utile).

## Dashboard aperçu, relevés, port Cloud DNS — 2026-09-25

Journée passée sur le tableau de bord et sur la connexion Sequoia. Les
onglets Énergie et Consommations par zone n'existent plus.

### Onglets

- **Aperçu** (onglet par défaut). Tuiles **depuis minuit** (Europe/Zurich,
  index de fin − index de début, comme `/decompte`) : production,
  consommation totale, autoconsommation (solaire sur place / production)
  et autonomie (solaire sur place / consommation). Le relevé de début doit
  être à moins de 3 h de la borne : sinon le dernier index connu est celui
  d'avant un trou de collecte, et le delta compterait ces jours-là
  (constaté le 2026-09-28, collecte arrêtée du 25 au 28). Même distinction
  de taux que `/decompte`.
- Courbe : **Solaire** = puissance `actual` du compteur de production ;
  **Consommation totale** = somme des `actual` de tous les consommateurs
  électriques du bâtiment (Arlopi : Grid + Solaire de chaque zone ;
  Horizon et Sequoia : compteurs de lot). L'axe part de **00:00** même
  s'il n'y a pas encore de point ; le survol affiche l'heure, pas le
  timestamp. Les deux aires se superposent (pas empilées en addition)
  pour que le solaire puisse passer au-dessus de la consommation.
- **Relevés** remplace Énergie. `GET /api/releves` : dernier index de
  chaque compteur `Meter` en `total` / `totalNeg` (pas la puissance).
  Tableau par site puis par zone.
- **Mode avancé** = l'ancien Explorer, avec confirmation avant d'entrer.
  La sidebar des capteurs n'est affichée que là. Sur Aperçu et Relevés
  la page prend toute la largeur (plus de `max-w-7xl`, navigation dans
  l'en-tête).

### Compteur solaire Sequoia

`pickProduction` prenait **Production Solaire**, figé (0 kWh le
25.09.2026, dernier point ancien). Le compteur qui avance s'appelle
**Solaire** (`Solaire (total)`, +11,5 kWh ce jour-là, cohérent avec les
11,4 kWh lus sur place). Règle : s'il existe un total de bâtiment dont
le libellé est exactement `Solaire (total)`, c'est lui ; sinon
`Production` / `PV Production` (Arlopi, Horizon). `Solaire & Batterie`
d'Arlopi n'est pas concerné.

### Moniteur de flux d'énergie

Le moniteur **du bâtiment** (plusieurs nœuds Load/Group ; pas les
moniteurs d'une seule zone) est de nouveau collecté : `include_types`
vaut `["Meter", "EFM"]`, et seuls les `actualN` reliés à un nœud
Production / Grid / Load / Group sont gardés. La courbe de l'aperçu
**ne s'en sert pas** : ces sorties n'ont pas d'historique Statistics,
seulement les points depuis le démarrage du poll. La courbe reste sur
les `actual` des compteurs.

### Trou de collecte comblé par Statistics

Les `actual` du poller ne couvrent que les heures où le collecteur
tournait. `scripts/backfill_statistics.py --since 2026-09-24` a importé
l'historique horaire du Miniserver dans `readings_hourly` (sans écraser
une heure déjà écrite) pour les trois sites : Arlopi 78 séries, Horizon
51, Sequoia 429. `/api/series/<id>/data` mélange déjà brut et horaire,
donc l'aperçu montre ces heures.

### Port distant qui change (Sequoia, et les autres)

Le port écrit dans `config.yaml` n'est pas stable. Sequoia était en
**55061** (connexion refusée) ; le port annoncé à la main (**52581**)
était fermé aussi. L'annuaire Loxone
(`https://dns.loxonecloud.com/?getip&snr=<série>&json=true`, champ
`IPHTTPS`) publiait **53581**, seul port ouvert. Après redémarrage :
poll Sequoia OK, 437 points.

`loxone_client.resolve_cloud_endpoint` relit hôte et port HTTPS à
chaque construction de client pour un hôte `*.dyndns.loxonecloud.com`.
Le port du yaml n'est qu'un repli si l'annuaire ne répond pas. Le
websocket du poller utilise le hôte et le port résolus, pas ceux figés.
Arlopi et Horizon avaient aussi changé de port ; le même mécanisme les
a rejoints.

## Décompte RCP simplifié — demande du 2026-09-25

**Travail du jour, demandé le matin.** La spécification est ci-dessous ;
le réalisé et ce qui reste sont dans la section suivante (« état en fin
de session »). Ne pas reprendre cette liste comme si rien n'avait été
fait.
Revoir `/decompte` pour en faire un décompte RCP (regroupement pour
consommation propre) juste, sur les données actuelles, et simplifier la
page. Le chiffrage sort du périmètre : plus de prix, plus de HT/TVA/TTC,
plus de panneau tarifs. Ce qui reste, ce sont les kWh (réseau, solaire
autoconsommé, consommation, taux d'autoproduction) et deux graphiques.

La page actuelle (`DecomptePage.vue`) sert de référence pour « comme
actuellement » : sélecteur de site, `GlobalBanner`, tuiles `PeriodeKpis`,
tableau `ZoneTable` (ligne de total incluse). Le mois se choisit aujourd'hui
dans une liste déroulante (« Mois à facturer »), indépendante d'un second
sélecteur « Historique affiché » qui borne les graphiques.

### Page cible

- **Choisir le site** — sélecteur conservé (un site à la fois, comme
  aujourd'hui).
- **Messages** — garder le bandeau d'erreur ou d'information actuel
  (`GlobalBanner`, et le message de chargement / d'absence de données).
- **Choisir le mois avec un calendrier** (plus la liste déroulante). Si
  le mois choisi est le mois en cours, le décompte s'arrête au **dernier
  point de mesure**, pas à la fin du mois calendaire.
- **Bandeau KPI actuel** (`PeriodeKpis` : consommation totale, acheté au
  réseau, solaire autoconsommé, taux d'autoproduction) — le garder, et
  vérifier qu'il se recalcule bien sur le mois choisi dans le calendrier.
  La tuile « Montant TTC » part avec le chiffrage.
- **Décompte par zone, pour ce mois** — colonnes conservées : zone,
  réseau, solaire, consommation, autoproduction (calculée), état. Ligne
  de **total** sous le tableau, comme aujourd'hui. Colonnes HT / TVA /
  TTC retirées.
- **Consommation mensuelle de l'immeuble** — graphique conservé
  (`EvolutionChart`). Vérifier que les données affichées sont les bonnes.
  On doit y voir la **production solaire comparée à la consommation de
  l'immeuble**.
- **Devenir de la production solaire** — graphique conservé
  (`SolaireChart`). Vérifier aussi les données qu'il affiche.
- **Tous les autres graphiques retirés** : « Répartition par zone »
  (`ZonesChart`) et « Les deux taux d'autonomie » (`TauxChart`).
- **Panneau Tarifs retiré** (`TarifsPanel`).
- **Téléchargement** — pouvoir produire un Excel et un CSV de ces
  chiffres (le décompte du mois choisi : par zone + total) et les
  télécharger.

Hors de la liste demandée, donc à retirer dans la simplification (la
page doit être plus simple) : le sélecteur « Historique affiché », le
tableau bâtiment sous le graphique solaire (`BatimentTable`), et le
dépliant « Compteurs de contrôle et correspondance des séries ».

### RCP sur les données actuelles

Le but n'est pas seulement de retirer des blocs. Le décompte doit être
une RCP correcte avec les données déjà en base. Rappel utile pour
l'implémentation (sections 2026-08-28 et 2026-09-09) : consommation
facturable d'une zone = part réseau + part solaire autoconsommée ;
`/decompte` n'est pas encore branché sur `repartition.py` (Sequoia
affiche encore les séries du Miniserver, dont la répartition historique
est fausse). La vérification des deux graphiques conservés et du tableau
fait partie du travail, pas un à-côté.

Export : la décision déjà prise (« Choix de stack figé », 2026-09-23)
tient — Excel côté serveur avec `openpyxl`, déclenché par une route
Flask, pas régénéré dans le navigateur. Le CSV suit le même principe.

## Décompte RCP simplifié — état en fin de session, 2026-09-25

La page demandée le matin est en place et commitée (`51720b5` à
`3dcadc0`). Le collecteur Flask a été **arrêté** à la demande de
l'utilisateur en fin de session (plus rien sur le port 5050). Pour
reprendre : depuis `backend/`, `../.venv/bin/python3 app.py config.yaml`.
`app.py` ne recharge pas le code tout seul (`use_reloader=False`) : un
serveur lancé avant un changement répond 404 sur les routes nouvelles.
C'est ce qui a bloqué le premier téléchargement Excel.

### Page

- Sélecteur de site conservé. Mois choisi avec un calendrier
  (`input type="month"`). Mois en cours : la période affichée va jusqu'au
  dernier relevé (`reading_delta` s'arrête déjà au dernier point connu).
- Bandeau KPI : consommation, réseau, solaire autoconsommé, taux
  d'autoproduction. Plus de tuile TTC. Les totaux additionnent les
  relevés présents.
- Tableau par zone : zone, réseau, solaire, consommation, état, plus la
  ligne Total. **Pas** de colonne autoproduction (retirée ensuite, sur
  demande) ni de HT/TVA/TTC.
- Graphique « Consommation mensuelle de l'immeuble » : barres côte à
  côte, consommation des zones et production solaire. Elles ne
  s'additionnent pas.
- Graphique « Devenir de la production solaire » : autoconsommé (vert) et
  injecté (bleu), empilés.
- Retirés : répartition par zone, les deux taux, panneau tarifs,
  sélecteur « Historique affiché », tableau bâtiment, dépliant des
  compteurs de contrôle.

### Données incomplètes

Un lot sans relevé n'empêche plus le décompte. Le total et les deux
graphiques utilisent les lots qui ont une paire réseau + solaire. Sous
le tableau, la liste des relevés manquants. Excel et CSV ne partent
qu'après un modal « Établir le décompte en l'état » si cette liste n'est
pas vide.

Chiffre vérifié sur MS-PPE-Sequoia, août 2026 : 22 lots, **6 880,7 kWh**
de consommation et **6 016,0 kWh** de production. Autoconsommation
connue **921,1 kWh**, injection **5 094,9 kWh**. L'injection est haute :
le solaire des lots sans relevé est compté comme injecté
(`production - autoconsommation connue`).

### Export

`GET /api/decompte/export.xlsx` et `GET /api/decompte/export.csv`
(`mois=YYYY-MM`, `miniserver=`). Colonnes : Mois (libellé, ex.
« Août 2026 »), Zone, Réseau, Solaire, Consommation, État, plus le
total. CSV en point-virgule et virgule décimale. `openpyxl==3.1.5`
dans `backend/requirements.txt`.

### Fait le 2026-09-28

`/api/decompte` passe par `evaluer_site`. Sequoia est en répartition
recalculée ; la page le dit sous le tableau. Août 2026 colle à
`export_appartement.py` (voir le backlog). Sur un mois antérieur au
2026-09-24, la production est « Production Solaire » : « Solaire (total) »
n'a pas d'heures avant cette date et ferait déclarer le bilan incalculable.

## Erreur de calcul dans Loxone Config (Sequoia) — 2026-10-02

Le bloc « Répartition Solaire » de MS-PPE-Sequoia calcule faux. Ce n'est
pas le collecteur. Relevé au 2026-10-02 sur les Statistics du Miniserver :
**2 029 heures** où le compteur d'achat du bâtiment n'a pas bougé, et
pourtant les sorties « Grid » des lots ont augmenté, **26 119 kWh**
d'achat au réseau physiquement impossible. Le bloc répartit de l'énergie
qui a été réinjectée comme si elle avait été consommée, et ces kWh
atterrissent sur « Grid ». Une correction faite ensuite dans Loxone
Config ne réécrit pas les Statistics déjà enregistrées : tout décompte
d'une période passée reste sur le compteur du lot (`Appartement N`),
pas sur Grid + Solaire.

Le compteur de production a aussi été remplacé dans cette config.
« Production Solaire » s'arrête le 9 septembre 2026 (le contrôle n'est
plus dans la structure ; les Statistics déjà importées sont reprises).
« Solaire (total) » commence le 10 septembre. Un mois à cheval sur les
deux additionne les deux écarts d'index. Septembre 2026, appartement 1 :
**77,11 kWh** (671,702 − 594,594 au 30 septembre 23 h 45), pas les 70,06
du dernier point du collecteur (28 septembre 17 h 55).

Le bandeau « relevés manquants » au-dessus du décompte ne s'affiche que
pour le mois choisi dans le calendrier.

## Mode avancé masqué — 2026-10-02

L'onglet **Mode avancé** du dashboard (l'ancien Explorer : séries brutes,
sidebar des capteurs, confirmation avant d'entrer) est caché
provisoirement. Aperçu et Relevés restent affichés. Le code de l'onglet
n'est pas retiré : `SHOW_ADVANCED_TAB` dans
`frontend/src/pages/dashboard/views/DashboardPage.vue` vaut `false` ;
le remettre à `true` réaffiche l'onglet.

## Barre de navigation — 2026-10-02

Une vraie navbar en haut de toutes les pages, sauf `/login` :
`frontend/shared/components/AppNavbar.vue`, montée dans `App.vue`.
Liens **Dashboard** (`/`), **Décompte** (`/decompte`), **Classification**
(`/admin`, admin seulement), lien actif souligné, compte connecté et
déconnexion à droite. Sous 640 px, un bouton « Menu » ouvre la liste.
Les liens et `AuthStatus` que chaque page dessinait dans son propre
en-tête sont retirés : la règle « chaque page garde son propre
`<header>` sans chrome partagé » (2026-09-23) ne tient plus. Chaque page
garde son titre (`h1`). Le dashboard n'a que les onglets Aperçu et
Relevés.

Vérifié en navigateur headless sur `config.demo.yaml` (compte `demo`) :
liens et lien actif sur les trois pages, aucun rechargement de bundle
entre pages, Classification présente pour un admin, menu mobile qui se
referme après un clic, déconnexion vers `/login`.

## Décompte chauffage, eau chaude, buanderie — 2026-10-16

L'export du décompte (`/api/decompte/export.xlsx` et `.csv`, mois choisi)
contient quatre tableaux. Demande de l'utilisateur : chauffage en énergie
seulement (pas le volume), eau chaude (pas l'eau froide), buanderie par
appartement.

- **Électricité** (onglet renommé de « Décompte » en « Électricité ») :
 consommation totale, solaire, réseau, puis **Buanderie (kWh)** si le
 mois en a une. Cette colonne n'est pas dans la consommation totale ni
 dans les montants : elle passe par le compteur des Communs et n'en est
 pas déduite. Montants (2026-10-16, sur demande) : seulement **Réseau
 TTC**, **Solaire TTC** et **Total TTC**, plus de colonnes HT ni TVA.
 Les cases de prix restent HT avec le taux de TVA à part (comme la table
 `tarifs`) : montant = kWh × prix HT × (1 + TVA). La buanderie n'a pas
 de montant.
- **Chauffage** (en kWh thermiques, « kWh th »), **Eau chaude** (m³) :
 une ligne par compteur (index de début, index de fin, consommation,
 Montant TTC), total de l'immeuble. Les Communs de Sequoia et le
 Commerce d'Arlopi ont deux compteurs de chauffage chacun. Chaque onglet
 a son prix HT (B4, CHF/kWh th ou CHF/m³) et sa TVA (B5) en cases jaunes ;
 pas de tarif en base pour ces postes, le prix part vide et la TVA
 reprend celle du tarif électrique du mois s'il y en a un.
- **Buanderie** : cycles (`CNrMachineAppXX`) et kWh (`CEnergieAppXX`) par
 appartement, depuis le 17.07.2026 (`billing.BUANDERIE_VALID_FROM`).
- CSV : une section par tableau, séparées par une ligne vide. Les totaux
 sont ceux des valeurs affichées, comme le classeur.
- Un onglet (ou une colonne) n'apparaît que si le site a ces compteurs :
 pas de buanderie à Arlopi, rien de tout ça à Horizon.
- **Frais supplémentaires** (ajouté le 2026-10-26, sur demande ; Excel
 seulement, pas dans le CSV) : onglet toujours présent, avant Relevés.
 Une ligne par zone de l'onglet Électricité, le nom de la zone est un
 lien interne vers sa ligne. Cases jaunes vides à remplir à la main :
 location des compteurs, frais exceptionnels, autres frais (CHF TTC),
 remarque. Total par ligne et total immeuble en formules. Rien n'est
 stocké en base ni repris dans les montants de l'onglet Électricité.

Code : `billing.resolve_postes` / `compute_postes` (index Statistics,
comme l'électricité). Leurs Statistics ne sont synchronisées qu'à
l'export (`sync_decompte(..., postes=True)`), pas à l'affichage de la
page : le premier export de Sequoia a pris ~27 s (import initial),
les suivants ~2 s. La page `/decompte` elle-même n'a pas changé.

Constats sur les données :

- Les compteurs de chaleur de Sequoia ont été renommés dans Loxone Config
 (« APP 01 compteur chaleur [5] », plus de « kWh »). Seul « volume »
 distingue l'énergie du volume. La règle de
 `scripts/export_appartement.py` (`chaleur.*kwh`) les ratait ; corrigée.
- **Sequoia, eau chaude App 41 = App 35** : les deux contrôles ont un
 historique Statistics identique (27 488 points, 23,616 → 23,735 m³).
 Un seul compteur est lu deux fois, celui de l'App 41 porte « [60!] »
 dans son nom. À signaler à l'installateur. L'onglet Eau chaude le
 signale automatiquement (« mêmes index en début et en fin de mois »).
- Un 4e site, **La Calbasse** (APP35 à APP49, « APPxx Chauffage » en
 kWhth et « APPxx Eau chaude »), est dans `config.yaml`. Il n'a pas été
 testé dans le décompte : aucune Statistics importée au 2026-10-16.

## Verdict de répartition par mois — 2026-10-26

Demande de l'utilisateur : les messages et le verdict de `/decompte`
(« Ces parts sont calculées… », heures impossibles) portent sur le **mois
choisi dans le calendrier**, plus sur tout l'historique. Avant, un seul
`evaluer_site` sur toute la fenêtre : à Sequoia, les mois d'avant la
correction de l'installateur (09.09.2026) condamnaient aussi les suivants
(« 2177 heures sur 2177 »).

- `payload["repartition"]` est un dict par mois (`"YYYY-MM"` →
  `{source, confiance_verifiee, raisons}`), lu par
  `billing.repartition_du_mois()` (classeur) et `repartitionMois` dans
  `DecomptePage.vue`. Les kWh de chaque mois suivent le verdict de ce mois.
- **La comparabilité des compteurs de bâtiment reste jugée sur toute la
  fenêtre** (`evaluer_site(..., bilan_reference=...)`, remplacé le
  2026-10-28 par `comparabilite=`, voir « Comparabilité jugée mois par
  mois ») : c'est une
  question d'emplacement des compteurs. Jugée par mois, Arlopi (compteur
  à l'onduleur) bouclait par hasard certains mois (juil.-sept. 2025,
  mars 2026) et passait à tort en répartition calculée. Seul l'audit des
  séries Loxone est mensuel.
- Constat du 2026-10-26 (Statistics, 10.09-02.10) : depuis la correction,
  Grid + Solaire des lots de Sequoia = consommation des lots à +0,4 %
  (+67 % en août). Il reste 52 kWh « impossibles » en 3 semaines (0,075 kWh
  par heure en médiane, bruit d'horodatage).
- **Seuils de l'audit (`repartition.py`), décidés le 2026-10-26** :
  - `SEUIL_KWH_IMPOSSIBLES_PCT = 5` (choix de l'utilisateur : « une
    installation de cette ampleur a forcément des pertes ») : les kWh
    achetés par les zones sans import du bâtiment ne condamnent le mois
    qu'au-delà de 5 % de la consommation des lots. Avant : une seule heure
    au-dessus de 0,01 kWh suffisait.
  - `SEUIL_ECART_SOLAIRE_PCT = 5` (ajouté en même temps, valeur prudente) :
    solaire attribué aux zones contre production − injection. Sans ce
    test, décembre 2025 et janvier 2026 passaient sur les séries Loxone
    alors qu'elles attribuent 293 kWh de solaire pour 1 281 autoconsommés
    (−77 %) : l'hiver, peu d'injection, donc peu d'heures impossibles.
  - Le test « production sans solaire attribué » ne compte plus les heures
    sans relevé de zone (Statistics locales des zones arrêtées au 02.10
    alors que la production continue : 143 heures comptées à tort).
- Effet sur Sequoia : tous les mois restent « calculée ». Après la
  correction, le solaire Loxone reste 10 à 17 % sous production −
  injection (probablement la **batterie**, ~600 kWh chargés et déchargés
  en 3 semaines). Relever `SEUIL_ECART_SOLAIRE_PCT` (vers 15-20 %) ferait
  passer les mois corrigés sur les séries Loxone. **Décision de
  l'utilisateur (2026-10-29) : le seuil reste à 5 %**, les parts de Sequoia
  restent recalculées pour l'instant. Le recalcul reste juste dans tous les cas.
- `scripts/export_appartement.py` (CLI) garde son propre verdict sur la
  plage demandée, non modifié. (Script supprimé le 2026-10-28.)
- **Synchro Statistics automatique** (2026-10-26) : thread `statistics-sync`
  dans `app.py`, toutes les `statistics_sync_hours` heures (défaut 6, 0 =
  off, 0 dans `config.demo.yaml`), première passe 120 s après le
  démarrage. Complète jusqu'à maintenant les index du décompte et des
  postes de chaque site. Avant, ils n'avançaient qu'à l'ouverture de
  `/decompte` ou à un export, et seulement jusqu'à la fin du mois demandé.
- **Sequoia, octobre 2026** (Statistics complètes au 26.10) : la RCP Loxone
  n'est juste que du 10.09 au 06.10. **À partir du 07.10, le Grid des lots
  tombe à ~1-2 kWh/jour** alors que le bâtiment importe 35 à 200 kWh/jour :
  tout part sur « Solaire » (16-26.10 : 1 798 kWh attribués pour 595
  autoconsommés). Nouvelle modification dans Loxone Config ? À signaler à
  l'installateur. L'audit le détecte, octobre reste en recalcul.
- **Sites renommés dans `config.yaml` le 2026-10-26 vers 13 h 40**, à la
  demande d'un futur client (`MS-Arlopi` → `Arlopy`, `MS-PPE-Horizon` →
  `Horizon`, `MS-PPE-Sequoia` → `Sequoia`) : le `series_id` contient le nom
  du site, donc nouvelles séries. Décision de l'utilisateur : les nouveaux
  noms doivent avoir les données des anciens. Migration faite le 2026-10-27
  par un script ponctuel (séries, relevés, horaires, Statistics, tarifs,
  accès et classifications manuelles recopiés sous le nouveau nom, sans
  écraser ses lignes ; anciens noms supprimés). Le script a été retiré du
  dépôt : un tel renommage ne doit plus se reproduire. `MS-PPE-Calbasse`
  (ancienne config, 2 contrôles communs sur 40, 5 h de données le 01.10)
  reste en base, non migré vers `La Calbasse`. `Horizon` n'avait aucune
  série sous son nouveau nom (l'ancien s'arrête le 16.10) : le
  Miniserver n'est plus joignable par le cloud Loxone (2026-10-27 :
  `dns.loxonecloud.com` répond `Code 482`, `PortOpen false`, connexion
  refusée ; les trois autres sites répondent 200). À voir sur place ou
  avec l'installateur (Internet du bâtiment, Remote Connect).

## Alerte de collecte — 2026-10-27

Horizon est resté muet 11 jours (16-27.10) sans que rien ne le signale.

- `GET /api/collecte` (connecté) : pour chaque site accessible au compte,
  `dernier_releve_ts` (lu en base par `db.last_reading_by_miniserver`, pas
  dans `_state`, vidé au redémarrage) et `en_retard` au-delà de
  `stale_alert_minutes` (config, défaut 60).
- `/health` (public) : `{"status": "ok" | "degrade"}` seulement, toujours
  en 200, pour une supervision externe et le healthcheck Docker. Plus de
  `last_error` (adresse d'un Miniserver), et depuis le 2026-10-30 plus de
  détail par site ni d'état des polls (noms des clients visibles de
  tous) : le détail est dans `/api/collecte`.
- Frontend : `shared/composables/useCollecte.ts` remplace
  `useHealthFooter` (qui lisait `/health` et montrait à tout compte les
  noms et erreurs de **tous** les sites). Bandeau
  `shared/components/CollecteBanner.vue` en haut du dashboard (« Horizon ne
  remonte plus de données depuis le 16.10, 17:24. »). Le détail du dernier
  relevé de chaque site est sur la page Communication.
- `tests/test_collecte.py` : premiers tests de route (client de test
  Flask, base temporaire, comptes admin et user).

**Aucune erreur système dans l'interface, admin compris** (demande de
l'utilisateur, 2026-10-27 : les end-users ne doivent pas voir les erreurs
techniques ; un dépliant « détail technique » pour l'admin a été jugé
inutile, retiré le jour même). Le message technique reste dans le log du
serveur, nulle part dans les réponses de l'API.

- `/api/decompte` : `statistiques_erreur` est une phrase fixe et courte
  (`app.MESSAGE_STATISTIQUES_INJOIGNABLES`, « Miniserver injoignable : les
  derniers jours peuvent manquer. »). `/api/collecte` ne renvoie aucun
  message d'erreur de poll.
- Frontend : `shared/api/http.ts` lève une `ApiError` (`status`) ; son
  `message` est technique, à garder pour `console.error`. Les pages
  affichent leur propre texte : connexion (« Identifiant ou mot de passe
  incorrect. » sur 401 ; avant, le JSON brut du backend), chargement et
  export du décompte, relevés. `/admin` (admin seulement) garde le message
  brut.

## Découpage du code — 2026-10-27

Démarré sur demande de l'utilisateur, en suivant
`docs/analyse-maintenabilite-2026-10.md` (structure cible section 5, ordre
section 7, règle « un commit déplace, un autre corrige »).

- **Filet avant tout déplacement** : `tests/conftest.py` (base copiée par
  test, app sans poller, heure figée, comptes admin/user),
  `tests/site_reference.py` (site synthétique déterministe « Ref »),
  `tests/test_routes.py` (chaque route : nominal, 401, 403, 400),
  `tests/test_reference_decompte.py` (réponse de `/api/decompte`, CSV et
  chaque onglet Excel comparés à `tests/snapshots/reference_decompte.json`).
  Un déplacement ne doit jamais modifier cette référence ; après un
  changement voulu du résultat : `UPDATE_SNAPSHOTS=1 python -m pytest
  tests/test_reference_decompte.py`, puis relire le diff.
- **Paquet** : `backend/src/loxone_collector/`, installé en éditable
  (`backend/pyproject.toml`, mêmes versions que `requirements.txt`, extras
  `websocket` et `dev`). Plus aucun `sys.path.insert`. `backend/app.py`
  n'est plus qu'un lanceur (`python app.py config.yaml` et le service
  systemd marchent comme avant) ; équivalent : `python -m
  loxone_collector.app config.yaml`.
- **Structure retenue** (décision de l'utilisateur, 2026-10-27 : couches
  des gabarits Python courants, mais à la taille du projet, sans dossier
  sans plus-value ; remplace la section 5.1 de l'analyse, qui est dans
  `docs/`, non versionné) :

  ```
  src/loxone_collector/
    app.py  config.py  db.py   create_app, configuration, tout le SQL
    api/                       Flask : auth.py, access.py, routes/ (Blueprints)
    services/                  billing/ (paquet), repartition, classification, statistics_sync
    loxone/                    client (HTTP), websocket, statistics
    exports/                   Excel et CSV du décompte (à sortir de billing)
    workers/                   poller, synchro Statistics (à sortir d'app.py)
  ```

  Volontairement absents tant qu'ils n'apportent rien : `schemas/`,
  `models/` (les dictionnaires actuels sont couverts par les tests),
  `repositories/` (`db.py` reste un fichier), `core/` (n'aurait contenu
  que `config.py`). Pas de FastAPI, Pydantic ni SQLAlchemy (Flask figé le
  2026-09-23). Dépendances : `api` et `workers` → `services` → `db`,
  `loxone`, `exports` ; rien ne remonte.
- Fait le 2026-10-27 : `auth` → `api/auth.py` ; `billing`, `repartition`,
  `classification` → `services/` ; `miniserver_statistics` →
  `services/statistics_sync.py` ; `loxone_client`, `loxone_ws_client`,
  `loxone_statistics` → `loxone/client.py`, `websocket.py`,
  `statistics.py`. Les noms de loggers n'ont pas changé.
- Fait ensuite : `app.py` découpé (940 → 80 lignes, il ne garde que
  `create_app`, `main` et l'enregistrement des Blueprints).
  `workers/poller.py` : poller, synchro Statistics (`state`, lu par
  `/health`, retiré le 2026-10-30). `api/access.py` : `current_cfg`, `read_conn`,
  `allowed_miniservers`, `admin_required`, `check_series_access`,
  `resolve_miniserver`, et `maintenant()`, seule source de l'heure des
  routes (les tests la figent). `api/routes/` : `auth`, `health`
  (`/health`, `/api/collecte`), `series` (sites, séries, relevés,
  puissance de l'aperçu), `decompte` (calcul, exports, tarifs), `admin`
  (classification). Mêmes 20 URL ; les corps de fonction ne diffèrent que
  par ces renommages (vérifié par comparaison d'AST).
- Fait ensuite : la mise en forme sort de `services/billing.py` (2 218 →
  1 083 lignes, il ne garde que le calcul). `exports/decompte.py` : lignes
  des tableaux (`export_lignes`, `lignes_compteurs`, `lignes_buanderie`,
  `etat_zone`) et CSV (`export_csv_lignes`). `exports/decompte_xlsx.py` :
  classeur (`build_decompte_workbook`, `_notes_classeur`, styles, onglets).
  Dépendances à sens unique : `exports` → `services/billing`, jamais
  l'inverse. Les 137 définitions sont identiques octet pour octet. Les
  sections plus anciennes de ce fichier qui citent
  `billing.build_decompte_workbook`, `billing.export_csv_lignes`, etc.
  désignent désormais ces deux modules.
- Fait ensuite : un seul module pour le protocole Statistics,
  `loxone/statistics.py` (chemin, décodage, `getStatisticInfo`,
  `fetch_raw_history`, agrégations). `services/statistics_sync.py` ne garde
  que la logique du décompte. `fetch_raw_history` conserve son contrat
  (figé par `tests/test_statistics_historique.py`) : coupure réseau →
  « échec de connexion » → `sync_decompte` abandonne le site ; tout autre
  HTTP, 401 compris → la série est sautée.
- Fait ensuite : `loxone/client.py: client_for(ms_cfg, timeout=10.0)`,
  seul point de construction d'un `LoxoneClient` (poller, route de
  puissance, synchro du décompte à `timeout=30`, 5 scripts).
- `ruff` (extras `dev`) configuré dans `pyproject.toml` : F, E, W, I ;
  ignorés : longueur de ligne (E501), affectations groupées (E702) et `l`
  de boucle (E741), voulus. Avant chaque commit, depuis `backend/` :
  `../.venv/bin/ruff check . && ../.venv/bin/python3 -m pytest -q`.
- Plus de dépendance circulaire `billing` ↔ `repartition` : `repartition`
  importait `billing` et `db` sans s'en servir ; `billing` importe
  désormais `repartition` en tête de module (plus d'import dans les
  fonctions).
- **`services/billing` est un paquet** (2026-10-28, point 2 de la liste de
  l'utilisateur) : le fichier unique de 1 225 lignes est découpé en
  `periodes.py` (mois, plages, fuseau), `compteurs.py` (quel compteur
  alimente quelle colonne : zones, bâtiment, production, réserves,
  `available_range`), `releves.py` (index de fin − index de début,
  ruptures, `lecture_absente`), `decompte.py` (tarifs, `compute_decompte`, cumul,
  Wallbox) et `postes.py` (chauffage, eau chaude, buanderie).
  `billing/__init__.py` réexporte tous les noms publics : `billing.X` et
  `from …billing import X` marchent comme avant ; une fonction privée
  s'importe depuis son sous-module (tests : `billing.decompte._lecture_zone`).
  Dépendances : `decompte` et `postes` → `periodes`, `compteurs`,
  `releves`, qui ne dépendent de rien dans le paquet. Découpage fait par
  script : les 69 définitions sont identiques (AST), référence inchangée.
  Les noms partagés entre sous-modules sont publics depuis le commit
  suivant : `source_ref`, `series_total`, `zone_label`, `zone_sort_key`,
  `lecture_absente` (anciens `_src`, `_totals`, `_zone_label`,
  `_zone_sort_key`, `_absent`).
- Le venv de cette machine a dû passer à pip 26 / setuptools 82 (pip 21 ne
  sait pas installer en éditable depuis un `pyproject.toml`).
- Les scripts restent dans `backend/scripts/` pour l'instant.
- Routes retirées le 2026-10-28, aucun écran ne les appelait :
  `GET /api/series/<id>/latest` et `/daily` (avec `fetchLatest`,
  `fetchDaily`, `aggregateMonthly` et `monthKey` côté frontend).
  `db.query_latest` / `query_daily_last` restent (relevés, billing).
  `/api/tarifs` est gardé sans écran : c'est le seul moyen de saisir les
  prix qui pré-remplissent le classeur Excel.

## Le décompte ne lit que la base — 2026-10-28

Choix de l'utilisateur (option 2 sur 3) : `GET /api/decompte` et les
exports n'appellent plus le Miniserver (avant : jusqu'à ~27 s d'attente,
et une page bloquée par un site injoignable).

- Les Statistics arrivent par `statistics_sync.synchroniser_site` (un
  verrou par site, résultat retenu dans `derniers_resultats`), appelé par
  la synchro de fond, désormais **toutes les heures**
  (`statistics_sync_hours` vaut 1 par défaut), et par `POST
  /api/decompte/actualiser` (`miniserver`, tout compte qui a accès au
  site ; séries de moins d'une heure sautées).
- La réponse du décompte porte `statistiques_jusqu_au` (plus récent index
  du décompte électrique) ; `statistiques_erreur` reflète la dernière
  synchro du site depuis le démarrage.
- Frontend (`DecomptePage.vue`) : « Relevés à jour au … » et bouton
  « Actualiser » à côté du mois ; après l'actualisation, le décompte est
  rechargé sans écran de chargement et le mois choisi est gardé. Un échec
  du Miniserver passe par le bandeau « Relevés pas à jour ».

## Décompte sur des dates libres — 2026-10-28

Besoin de l'utilisateur : des décomptes sur plusieurs mois, et sur des
dates quelconques (départ d'un locataire en cours de mois). Porté dans
l'API, puis `scripts/export_appartement.py` supprimé (plus aucun double
moteur de décompte).

- **Calcul** : `billing.periodes_plage(start, end)` découpe la période en
  mois calendaires, le premier et le dernier rognés aux dates. Chaque
  morceau est calculé comme un mois de la page (son verdict de
  répartition ; bilan du bâtiment jugé sur toute la plage des données via
  `compute_decompte(..., fenetre=...)`), puis `billing.cumul_periodes`
  additionne. **Un mois sans relevé laisse le total de la zone vide**
  (règle reprise du CLI : jamais un total incomplet en silence). Verdict
  `"mixte"` si les mois n'ont pas la même source. Chauffage, eau chaude,
  buanderie : index de fin − index de début sur toute la période.
- **API** : `GET /api/decompte?du=YYYY-MM-DD&au=YYYY-MM-DD` (`au` inclus,
  heure de Suisse ; réponse ramenée à une période, `periode_cle`), et
  `export.xlsx` / `export.csv` avec `du` / `au` ou `mois`. 400 si date
  invalide, fin avant début, plus de 36 mois (`EXPORT_MAX_MOIS`) ou aucune
  donnée. Un export d'un mois est identique à avant (référence inchangée).
  Classeur et CSV : onglet / section « Détail par mois » pour une plage.
- **Page** : un seul calendrier (`decompte/components/PeriodPicker.vue`,
  sans dépendance) : premier jour puis dernier jour, ou « Tout le mois ».
  KPI, tableau, messages et téléchargements suivent la période ; les deux
  graphiques restent l'historique mensuel. Un mois entier lit le payload
  déjà chargé ; des dates libres appellent l'API.
- Comparaison avec le CLI avant suppression (copie de la base de prod) :
  identique sur Sequoia (janv.-août, août-oct.) ; Arlopy nov.-juil. :
  l'API est juste, le CLI recalculait à tort (verdict sur la seule plage,
  limite connue de `bilan_exploitable`) ; La Calbasse : le CLI ignorait la
  PAC. La règle Wallbox (0 kWh avant le 04.03.2026,
  `billing.WALLBOX_VALID_FROM`) est passée dans `billing` : la page la
  montrait en « données incomplètes » de janvier à mars 2026.
- Perdu avec le CLI, non repris (pas demandé) : l'eau froide, le volume
  de chauffage et les compteurs de contrôle dans les classeurs.
  `sync_decompte` a perdu `toutes_les_series`, `start_ts` et `end_ts`, qui
  ne servaient plus.
- **Décompte d'un seul appartement** (repris le même jour, départ d'un
  locataire) : `zone=<code>` (ex. `APP35`) sur `export.xlsx` / `.csv`,
  avec un mois ou des dates libres. Le calcul reste celui de l'immeuble
  entier (verdict, bilan) ; `exports/decompte.restreindre_a_zone` retire
  les autres zones de tous les tableaux (électricité, détail par mois,
  chauffage, eau chaude, buanderie, frais, relevés), et la note « Sous
  réserve » ne reste que si elle concerne cette zone. Titres « … — <site> —
  App 35 », ligne « Total » au lieu de « Total immeuble », fichier
  `decompte-<site>-APP35-<période>`. Zone inconnue : 400.
  Le nom vient du `Content-Disposition` de Flask, sans guillemets quand il
  n'a pas de caractère spécial : `shared/api/http.ts::downloadFile` le lit
  avec ou sans, attache le lien à la page et ne révoque le fichier qu'au
  bout d'une minute (2026-10-29 : l'utilisateur recevait des fichiers
  tous du même nom).
- **Page restreinte à un appartement** (même jour, sur demande) : liste
  « Zone » à côté du calendrier. Avec une zone choisie, toute la page ne
  porte que sur elle (KPI, tableau avec une ligne « Total », relevés
  manquants, note « Sous réserve » via `reserves_zones`, téléchargements)
  et les deux graphiques de l'immeuble sont masqués. Le filtrage se fait
  dans la page (`affiche`), sans appel au serveur ; le choix survit au
  changement de période et revient à « Tout l'immeuble » au changement
  de site.
- **Graphiques mensuels déplacés** (même jour, point « 9.1 » de
  l'utilisateur) : « Consommation mensuelle de l'immeuble » et « Devenir
  de la production solaire » quittent `/decompte` pour la page
  Graphiques (`/`), sous l'aperçu du jour, dans une section « Historique
  mensuel » (`dashboard/components/HistoriqueMensuel.vue`, qui lit
  `GET /api/decompte` du site affiché). `EvolutionChart.vue`,
  `SolaireChart.vue` et leurs options (`utils/charts.ts`) sont passés de
  `pages/decompte/` à `pages/dashboard/`.

## Comparabilité jugée mois par mois — 2026-10-28

Point 3 de la liste de l'utilisateur, règles validées par lui :

1. **Le site** : les compteurs de bâtiment sont comparables à la somme des
   zones si au moins **2/3 des mois calculables** bouclent à ±15 %
   (`repartition.comparabilite_site`, `MAJORITE_MOIS_BOUCLANT`). Avant :
   un seul pourcentage sur toute la fenêtre, où les saisons se
   compensaient (Arlopi : −35 à −44 % l'hiver, +100 à +133 % l'été ;
   janvier-mai donnait +7,5 %) et où un mois aberrant pesait tout (mai
   2025 à +61 445 %). Pas de nombre minimal de mois (La Calbasse : 1 sur 1).
2. **La période** : elle doit boucler elle-même ; sinon ni audit ni
   recalcul, raison « bilan du bâtiment hors tolérance sur cette période ».

`billing.compute_decompte` calcule le bilan de chaque mois de la fenêtre
des données (`_bilan_periode`), puis passe `comparabilite=` à
`evaluer_site` pour chaque période. Vérifié sur la copie de prod du
2026-10-28 : mêmes verdicts et mêmes kWh sur les quatre sites (Arlopy 3
mois sur 18, Sequoia 12/12, La Calbasse 1/1, Horizon sans bilan) ; seule
la raison d'Arlopy change (« bilan bouclé sur 3 mois sur 18 »). La
protection porte sur l'avenir : un hiver de plus pouvait ramener le
total d'Arlopy sous 15 %.

## Méthode des parts réservée à l'admin — 2026-10-29

Décision de l'utilisateur : sur `/decompte`, les messages sur la façon
dont les parts réseau / solaire sont obtenues (« Ces parts sont
calculées… », « mixte », « mesures du Miniserver » non revérifiées, et la
liste des raisons) ne s'affichent qu'à un compte `admin` (`estAdmin` dans
`DecomptePage.vue`). Pour un `user`, le décompte est établi d'un commun
accord sur la base calculée, sans détail de méthode. L'API renvoie
toujours `repartition`. Même règle dans les exports (le même jour) :
`build_decompte_workbook(..., methode=)` et `export_csv_lignes(...,
methode=)`, à `current_user.is_admin` dans les routes. Pour un `user`,
plus de note « Ces parts… » dans l'onglet Électricité, ni de colonne
« Parts réseau / solaire » ni de légende « calculées / Miniserver » dans
le détail par mois (classeur et CSV). La référence
`reference_decompte.json` est prise en admin : inchangée.

## Historique mensuel des graphiques — 2026-10-28

Constat : sur la page Graphiques, l'historique mensuel était vide pour
La Calbasse (octobre sans relevé avant le 1er) et Horizon (le décompte n'a
aucun chiffre pour ce site), et Sequoia montrait novembre 2025 à 0.
Décisions de l'utilisateur : un graphique incomplet plutôt qu'un axe vide ;
pour Horizon, la consommation (somme des lots) et la production, sans
autoconsommation ni injection. Couleurs gardées telles quelles.

- `GET /api/historique?miniserver=` (`services/historique.py`), lu par
  `HistoriqueMensuel.vue` à la place de `/api/decompte`. **Le décompte ne
  change pas.** Un mois complet a les chiffres du décompte (même calcul,
  même fenêtre de bilan ; testé dans `tests/test_historique.py`).
- Premier mois : il part du premier minuit qui suit le DERNIER compteur
  (zones et bâtiment) à démarrer ce mois-là. Un compteur seul en avance ne
  compte pas (La Calbasse : « Compteur Intro » dès le 01.10, lots le
  14.10), ni un compteur ajouté un autre mois (Wallbox de Sequoia). Un mois
  sans jour mesuré disparaît.
- Un mois sans aucune zone vraiment relevée n'a pas de consommation (la
  Wallbox de Sequoia vaut 0 par règle, sans relevé : novembre 2025 à 0).
- Site sans part réseau / solaire par lot (Horizon) : consommation = somme
  des compteurs de lot, vide si l'un manque ; production = `… PV Production
  (total)` du bâtiment (Statistics, sinon relevés du collecteur, présents
  depuis le 02.09.2026). Le graphique « Devenir de la production » est
  remplacé par une phrase. Le bilan du bâtiment d'Horizon ne boucle pas
  (septembre 2026 : −56 % ; octobre : −102 %) : rôle de « Import Q125 »
  et « Compteur Général Oiken » (95 000 kWh en trois semaines) à éclaircir
  avec l'installateur.
- **Toujours les 12 derniers mois** (mois en cours compris, demande de
  l'utilisateur du 2026-10-29) : un mois sans relevé est renvoyé vide
  (`vide`, sans étoile) pour que l'axe garde ses 12 mois (La Calbasse :
  11 mois vides puis octobre). Le bilan du bâtiment reste jugé sur toute
  la plage des données, comme le décompte.
- Chaque mois tronqué ou en cours a une étoile sur l'axe ; sous les
  graphiques, « Mois incomplets » avec ses dates (« plus de relevé
  ensuite » si la collecte s'est arrêtée : `releves_arretes`).
- Sur la copie de prod : La Calbasse octobre du 16 au 28.10 (2 587 kWh
  consommés, 830 produits) ; Horizon mai (dès le 22.05) à octobre (jusqu'au
  16.10) ; Sequoia novembre 2025 du 20 au 30.11 ; Arlopy inchangé.
- Aperçu du jour : plus de graduation à moins d'un quart de pas de la
  dernière (« 15:00 » et « 15:09 » se chevauchaient).

## Catégorie Loxone « hors-décompte » — 2026-10-28

Demande de l'utilisateur : pouvoir écarter depuis Loxone Config un
compteur qui ne mesure rien de facturable, sans règle de nom dans le code.
Cas d'origine : **« Communs sans PAC »** de Sequoia, ajouté le 16.10 par
l'installateur. C'est une valeur calculée (Communs − PAC : 52,09 − 23,15 =
28,94 kWh sur une semaine). L'aperçu du jour l'additionnait aux Communs, et
son doublon supprimé au bout de 3 minutes (contrôle `2175e050`) bloquait la
tuile Consommation (« relevés incomplets »).

- Convention : catégorie Loxone **`hors-décompte`**. Elle est lue dans
  `LoxAPP3.json`, stockée dans `series_meta.category` et relue à chaque
  poll ; l'identifiant de la série ne change pas.
- `classification.est_hors_decompte(category)` : comparaison sans casse,
  accents, espaces ni tirets, à deux fautes de frappe près
  (`HORS_DECOMPTE_TOLERANCE`, distance de Levenshtein). « Hors décompte »,
  « HorsDecompte », « hors-decomtpe » passent ; « Décompte » non.
- `billing.series_du_decompte(series)` retire ces séries avant toute
  résolution : routes du décompte (`_series_du_site`), synchro Statistics,
  `audit_repartition.py`, `export_mesures_xlsx.py`. `GET /api/series`
  renvoie `hors_decompte` par série ; l'aperçu du jour les ignore. La page
  Matériels et `/admin` les montrent toujours.
- **Pas pour un compteur en panne** : il doit rester signalé (alerte de
  collecte, données incomplètes).
- Vérifié sur la copie de prod avec la catégorie posée sur « Communs sans
  PAC » : décompte identique sur les quatre sites (seule la mention
  d'ambiguïté des Communs de Sequoia disparaît) ; aperçu de Sequoia du
  2026-10-28 : consommation 101,1 kWh au lieu de « — ».
- **Reste à faire par l'utilisateur dans Loxone Config** : poser la
  catégorie (Sequoia : `Communs sans PAC`, `Boiler ecs mesuré aussi ?`,
  `M1`-`M6 Zähler`). **Pas `PAC déjà mesuré`** : depuis l'étape 6 de la
  page Paramètres (2026-11-24), c'est la ligne PAC de Sequoia. Ensuite seulement, retirer du code les
  règles de nom devenues inutiles (`déjà mesuré`, `mesuré aussi`, `zähler`
  dans `dayBalance.ts`).
- **Compteurs supprimés de Loxone Config** (fait le même jour) :
  `db.series_retirees(conn)`, une série dont `updated_at` (réécrit à
  chaque poll pour tout point de la structure) a plus d'un jour de retard
  (`RETIREE_APRES_S`) sur le dernier passage **de son site** ; un site
  injoignable n'est donc pas tout entier « retiré ». `GET /api/series`
  renvoie `retiree` ; seul l'aperçu du jour les ignore. **Le décompte les
  garde** : un compteur remplacé (« Production Solaire » de Sequoia,
  arrêté le 09.09) porte l'historique des mois passés. Sur la prod du
  2026-10-28 : le doublon de « Communs sans PAC » (contrôle `2175e050`,
  3 minutes de vie le 16.10) et « Valeurs Résiduelles (actual4) » de
  La Calbasse. La consommation du jour de Sequoia s'affiche de nouveau.

## Docker — 2026-10-30

Phase B du plan (`docs/plan-docker-vps.md`), cible VPS Infomaniak (amd64,
images construites sur le VPS). Fichiers versionnés :

- `backend/Dockerfile` : Python 3.12-slim, étapes `base`, `test` (ruff +
  pytest : `docker build --target test backend`, 261 tests verts en 3.12
  sans correction) et `prod` (dernière, par défaut : uid 1000 `app`,
  waitress sur 8000, healthcheck sur `/health`). `chmod -R a+rX /app` :
  des fichiers du Mac sont en 600 et l'utilisateur de l'image ne les lisait
  pas.
- `frontend/Dockerfile` : build Vite puis `caddy:2-alpine` avec `dist/`.
- `.dockerignore` **dans chaque contexte** (`backend/`, `frontend/`), pas
  à la racine : Docker ne lit que celui du contexte. Jamais `.env`,
  `config.yaml` ni `data/` dans une image.
- `deploy/Caddyfile` : `/api/*` et `/health` vers `api:8000`, fallback
  SPA, `/assets/*` en cache long, tout le reste en `no-cache`
  (`@pages not path /assets/*` : le matcher porte sur le chemin demandé,
  avant `try_files`, donc `/decompte` est bien couvert), HSTS.
- `compose.yaml` (racine) : `api` sans `ports:` (Docker contourne ufw),
  `web` sur 80/443. `DOMAIN` et `ACME_EMAIL` dans `.env` à la racine
  (`.env.example`), distinct de `backend/.env`.
- `deploy/compose.demo.yaml` + `deploy/config.demo.yaml` : démo sans
  Miniserver (`collecte_active: false`) dans un volume à part ; la base de
  prod n'est jamais montée. Essai sur le Mac avec `DOMAIN=localhost`,
  répétition sur le VPS.
- `deploy/backup.sh` : `.backup` SQLite, `integrity_check`, gzip, 14 jours
  dans `backups/` (gitignored). restic : phase E.
- `serve.py` gère SIGTERM : en PID 1, Python l'ignorait et `docker stop`
  attendait les 30 s de `stop_grace_period` (redémarrage : 30 s → 0,3 s).

Vérifié sur le Mac (Docker Desktop, arm64) : HTTP → HTTPS, `/health`,
fallback de `/decompte` en `no-cache`, assets en cache long et gzip,
cookie `Secure; HttpOnly; SameSite=Lax`, port 8000 injoignable de
l'extérieur, IP du client lue derrière Caddy (limiteur), parcours
navigateur (connexion, décompte, CSV et Excel, graphiques, matériels,
rechargement avec session). Images : API 251 Mo, web 90 Mo.

## Collecte désactivable — 2026-10-30

Phase A du plan de déploiement (`docs/plan-docker-vps.md`, § 9) :
`collecte_active: false` dans la config lance l'API sans poller ni synchro
Statistics (avertissement dans le log), et `POST /api/decompte/actualiser`
répond depuis la base sans interroger le Miniserver. Pour faire tourner une
copie de la base de prod (répétition sur le VPS, essais sur le Mac) sans
doubler la collecte de l'instance en service. Défaut `true`. La maintenance
quotidienne (downsampling, checkpoint WAL) vit dans la boucle du poller :
elle ne tourne pas non plus. Seule `POST /api/apercu/puissance` lit encore
le Miniserver (courbe du jour, en lecture seule, rien n'est écrit).

## Convention de nommage Loxone (La Calbasse) — 2026-10-26

**La Calbasse est le premier site avec une configuration Loxone
normalisée.** Décision de l'utilisateur : Arlopi, Horizon et Sequoia
seront renommés dans Loxone Config pour suivre la même convention, afin
de simplifier le repérage des compteurs et les règles du code. Toute
nouvelle règle doit viser cette convention en priorité ; les noms
historiques des autres sites ne sont que des cas de transition, à
retirer une fois le site renommé.

Convention relevée sur La Calbasse (nom du contrôle `Meter`, sans le
suffixe d'état) :

| Niveau | Nom | Catégorie | Unité | Rôle |
|---|---|---|---|---|
| Lot | `APPxx` | Energie | kWh | consommation électrique du lot (compteur de facturation) |
| Lot | `APPxx Réseau` / `APPxx Solaire` | Energie | kWh | part réseau / solaire du lot |
| Lot | `APPxx Chauffage` | Chauffage | kWhth | chaleur du lot |
| Lot | `APPxx Eau chaude` | Eau | (vide) | eau chaude du lot (m³) |
| Communs | `Commun` | Energie | kWh | consommation des communs |
| Communs | `Communs Réseau` / `Communs Solaire` | Energie | kWh | part réseau / solaire des communs |
| Bâtiment | `Compteur Intro` | Energie | kWh | raccordement : `total` = import, `totalNeg` = injection |
| Bâtiment | `Compteur PV` | Energie | kWh | production solaire |
| Bâtiment | `PAC` (+ `PAC Réseau` / `PAC Solaire`) | Energie | kWh | pompe à chaleur, hors lots et hors Communs |
| Bâtiment | `Boiler` | Chauffage | kWhth | production de chaleur (pas de l'électricité) |
| Tout niveau | (nom libre) | `hors-décompte` | | valeur calculée ou sous-compteur déjà compté ailleurs : jamais compté (depuis le 2026-10-28) |

- Pièce Loxone d'un lot : `APPxx <nom de l'occupant>`. Compteurs du
  bâtiment dans `Local Électrique` / `Local chauffage`. Moniteur de flux
  (EFM, pièce `Central`) : `Compteur PV` (actual0), `Compteur Intro`
  (actual1), `Appartements` (actual2), `Les Communs` (actual3),
  `Valeurs Résiduelles` (actual4).
- **Les compteurs de chaleur (catégorie Chauffage, unité `kWhth`) sont
  classés `energie_consommee`** comme l'électricité : toute somme
  électrique doit les exclure (unité en `…th` ou libellé « chauffage » /
  « chaleur »).
- Bilan validé le 2026-10-26 : import 92,65 + PV 51,74 − injection 0,98
  = 143,4 kWh, contre 15 lots 34,9 + Commun 17,9 + PAC 88,9 = 141,7 kWh
  (−1,2 %). La PAC fait partie de la consommation du bâtiment.
- Les `APPxx Réseau` / `APPxx Solaire` sont encore quasi à zéro au
  2026-10-26 (sauf `APP47 Réseau`, voir backlog) : la consommation d'un
  lot se lit sur `APPxx`.

**Aperçu du dashboard adapté** (`frontend/src/pages/dashboard/tabs/apercu/dayBalance.ts`) :
avant, la production était vide et la consommation affichait
150 052,6 kWh (les `APPxx Chauffage` additionnés à l'électricité).
`pickProduction` reconnaît `Compteur PV (total)`, `pickExport`
`Compteur Intro (totalNeg)`, `lotConsumptionSeries` exclut tout compteur
thermique et ajoute `PAC (total)` du bâtiment (« PAC déjà mesuré » de
Sequoia reste exclu). Arlopi, Horizon et Sequoia donnent exactement les
mêmes chiffres qu'avant.

**Règles du code qui portent sur les anciens noms**, à revoir quand le
site concerné sera renommé :

- `pickProduction` : `Solaire (total)` (Sequoia), `Production` (Arlopi),
  `… PV Production` (Horizon).
- `pickExport` : `Réseau` / `Alimentation` en `totalNeg`.
- `zoneGridSeries` / `usesZoneSplit` : `Grid` (Arlopi) ; Sequoia est
  écarté par son nom de site. La Calbasse dit `Réseau`, pas `Grid`.
- `SOLAR_ZONE` (`solaire|\bsol\b`) : les sorties `Sol` de Sequoia.
- `lotConsumptionSeries` : exclusions `cenergie`, `nrmachine`, `zähler`,
  `déjà mesuré`, `mesuré aussi` (Sequoia).
- Côté Python : `billing.resolve_zones` / `resolve_batiment` /
  `resolve_postes`, `CONTROLE_EXCLUDE_RE`, `ZONE_LABEL_OVERRIDES`,
  `WALLBOX_LABEL_RE`, et le motif d'appartement
  de `classification.py` (qui reconnaît déjà `APPxx` et `Commun`).

**`/decompte` sur La Calbasse, vérifié le 2026-10-27** (Statistics depuis
le 14.10) :

- `billing` ne reconnaissait aucun compteur de bâtiment : bilan
  incalculable. `BATIMENT_PRODUCTION_RE` prend `Compteur PV (total)`
  (libellé exact : les `Compteur PV PPE / garages / Production` d'Horizon
  ne sont pas la production), `BATIMENT_RESEAU_RE` `Compteur Intro`.
- **La PAC est une ligne du décompte, comme les Communs**
  (`billing.PAC_BATIMENT_RE`, zone `PAC`, avec `PAC Réseau` / `PAC
  Solaire`). Sans elle, ses kWh (60 % du bâtiment) n'étaient facturés nulle
  part et le bilan ne bouclait pas. Avec elle, octobre boucle à +2,6 %.
  « PAC déjà mesuré » de Sequoia (dans les Communs) reste hors zone.
  **Sous réserve** (décision de l'utilisateur, 2026-10-27) : selon lui la
  PAC est un sous-compteur du Commun, mais les données disent le contraire
  (octobre : PAC 1 328 kWh, Commun 171 kWh ; un sous-compteur ne peut pas
  dépasser son compteur parent). La ligne reste affichée et comptée, avec
  une note « Sous réserve » sous le tableau de `/decompte` et dans les
  notes du classeur (`billing.RESERVES_ZONES`, `payload["reserves"]`).
  À trancher par un contrôle de l'installation physique.
- Chauffage et eau chaude : un compteur par lot, bien lus par
  `resolve_postes` ; `CONTROLE_EXCLUDE_RE` écarte déjà `APPxx Chauffage`.
- Les `APPxx Réseau` / `Solaire` du Miniserver sont faux : saut le
  26.10 vers 16 h sur tous les lots (`App 37 Solaire` +4 986 kWh, `App 47
  Réseau` +10 551 kWh pour 20 et 45 kWh consommés). L'audit les rejette,
  octobre est en répartition calculée sur `APPxx`.
- Octobre ne donne aucun kWh par zone : pas de relevé avant le 1er
  (« pas de relevé avant le début de la période »), comme le mois de pose
  d'Arlopi. Premier mois complet : **novembre 2026**.
- Arlopy, Horizon et Sequoia : zones et compteurs de bâtiment identiques
  avant et après ces règles.

## Barre latérale — 2026-10-27

La barre du haut (`AppNavbar.vue`) est une barre latérale
(`shared/components/AppSidebar.vue`), en deux parties : Équipements
(Communication, Matériels) et Outils (Graphiques, Décompte).
Classification est masquée depuis le 2026-10-28
(`SHOW_CLASSIFICATION` dans `AppSidebar.vue`, `false`) : la page
`/admin` et sa route restent, le lien n'est plus dans la barre. Le
site affiché est mémorisé (`site-actif`) et sert
aux outils et à la liste de matériels. À partir
de 1024 px elle reste affichée et le contenu est décalé d'autant. En
dessous, une barre avec le bouton menu ouvre un tiroir (fermeture au
clic dehors, à Échap, ou en changeant de page).
Au passage du seuil de 1024 px, le tiroir se ferme sans animation
(`sansTransition`, 2026-10-29) : avant, la barre glissait hors de l'écran
pendant 200 ms et ressemblait à un tiroir resté ouvert.
`/login` n'a pas cette barre. Le fond de page est forcé clair
(`color-scheme: light` dans `style.css`) : l'app n'a pas de thème sombre.

**Site affiché visible partout (2026-10-28)** : en tête de la barre
latérale, `shared/components/SiteSwitcher.vue` (liste déroulante si le
compte a plusieurs sites, le nom seul sinon) ; sous 1024 px, le nom du
site est aussi une pastille dans la barre du haut, qui ouvre le tiroir.
Avant, plus aucun écran ne permettait de changer de site
(`selectSite` n'était appelé nulle part). `useSiteActif` vide la liste
des sites quand le compte change sans rechargement (sinon les sites
d'autres clients restaient listés) et ne charge rien sans compte connecté.

## Déploiement VPS — 2026-10-30

Phases C à F du plan (`docs/plan-docker-vps.md`) faites le même jour.
L'application tourne sur le VPS depuis environ 16 h 30.

- **VPS** : Infomaniak VPS Lite, Ubuntu 26.04 amd64, 4 CPU, 4 Go, 80 Go,
  IPv4 179.237.66.11, IPv6 2001:1600:18:203::203, utilisateur `ubuntu`
  (clé SSH seule, root interdit), ufw (22, 80, 443 tcp/udp), swap 2 Go,
  fuseau Europe/Zurich, mises à jour de sécurité automatiques, Docker
  officiel (`live-restore`, logs limités). Dépôt cloné dans
  `/srv/loxone-collector` avec une clé de déploiement GitHub en lecture
  seule (`git pull` pour mettre à jour).
- **Domaine** : `https://loxone-collector.123-soleil.ch` (DNS A/AAAA chez
  Infomaniak), certificat Let's Encrypt gardé dans le volume
  `loxone-collector_caddy_data` : **ne pas le supprimer** (limites de
  Let's Encrypt).
- **Config du VPS** : `backend/config.yaml` = celui du Mac avec `port: 8000`,
  `trusted_proxy: "*"`, `cookie_secure: true`. `backend/.env` : une
  `SECRET_KEY` propre au VPS (les sessions du Mac n'y valent rien) et les
  six `LOXONE_*` de prod. `.env` à la racine : `DOMAIN`, `ACME_EMAIL`.
- **Bascule** : base copiée par `.backup` (`integrity_check` ok), gardée
  sur le Mac en `backend/data/loxone-bascule.db` (archive). Totaux du
  décompte identiques sur le VPS (septembre 2026 : Arlopy 1 281,44 kWh,
  Sequoia 3 287,34 ; La Calbasse 16-28.10 : 2 659,27).
- **Piège rencontré** : `pyloxone-api` 0.2.4 (dernière version) exige
  `websockets<10`, qui passe `loop=` à `asyncio.Lock` : refusé dès Python
  3.10 (« Lock.__init__() got an unexpected keyword argument 'loop' »),
  donc aucun poll dans l'image 3.12. Les tests ne l'ont pas vu (aucun ne
  passe par le websocket). Correctif : `websockets==13.1`, et
  `pyloxone-api` installé avec `--no-deps` (`requirements-websocket.txt`,
  Dockerfile, README). Vérifié sur un Miniserver réel, puis en prod.
- **Sauvegardes** : restic vers Infomaniak Swiss Backup en **OpenStack
  Swift** (appareil « espace de stockage libre » `vas-loxone-collector`,
  200 Go), dépôt `swift:loxone-collector-backup:/`, identifiants dans
  `~/.config/restic/env` sur le VPS (chmod 600, apostrophes droites : des
  apostrophes typographiques collées depuis le Mac ont vidé
  `OS_AUTH_URL`). `OS_AUTH_URL` =
  `https://swiss-backup02.infomaniak.com/identity/v3`, domaines `default`,
  région `RegionOne`. Le mot de passe restic est gardé aussi hors du VPS.
  Dépôt initialisé, sauvegarde et restauration d'essai validées.
- Les avertissements `Unclosed <httpx.AsyncClient>` dans les logs viennent
  de `pyloxone-api`, sans effet. Des `waitress.queue: Task queue depth`
  sont apparus au premier affichage des graphiques (base pas encore en
  cache ?) : à surveiller.

**Reste à faire (prochaine session)** :

1. VPS : premier `./deploy/backup.sh` fait le 2026-11-03 (environ 5 min
   pour 2,6 Go : ne pas l'interrompre ; snapshot restic envoyé), cron
   `30 2 * * * /srv/loxone-collector/deploy/backup.sh >>
   /srv/loxone-collector/backups/backup.log 2>&1` en place. **Reste le
   test de restauration** (`restic restore`, `gunzip`, `integrity_check`)
   dans `~/restore-test`, **pas dans `/tmp`** : « Disk quota exceeded »
   en décompressant la base (2,6 Go) le 2026-11-03.
2. UptimeRobot : compte créé le 2026-11-03 ; moniteur Keyword sur
   `/health`, mot-clé `"ok"`, 5 min, alerte e-mail (vérifier qu'il est Up).
3. Phase G : README (section Production), `docs/commandes.md`, plan
   marqué fait.
4. Optionnel : ping healthchecks.io en fin de sauvegarde
   (`BACKUP_PING_URL`, déjà prévu dans `backup.sh`).

## Renommage d'Arlopy et d'Horizon, décomptes sept.-oct. — 2026-11-02

Arlopy et Horizon ont été renommés dans Loxone Config (convention de La
Calbasse). Décomptes de septembre et octobre produits en local (Statistics
jusqu'au 02.11) : `docs/decomptes-2026-09-10/` (un classeur par site et
par mois, vue client, prix vides), écarts dans
`docs/ecarts-decompte-<site>-2026-09-10.md`. Pas de décompte pour Horizon
(demande de l'utilisateur).

- **Rez_Jardin** (tiret bas) : `DEFAULT_APARTMENT_PATTERN` accepte
  `Rez[\s_]*Jardin`, `extract_apartment` retire aussi `_`. Sans ça la zone
  disparaissait du décompte. Rattachée en prod au poll suivant le
  déploiement.
- **Chauffage du Commerce d'Arlopy** : seulement `Commerce Chauffage ancien`
  et `… ancien 2` ; `Commerce Chauffage` (depuis le 27.10) est écarté
  (`billing/postes.CHAUFFAGE_PAS_ENCORE_RE`) jusqu'à l'abandon des anciens.
- **Arlopy, recâblage le 21.09.2026 à 2 h** (mise en service de la
  batterie) : avant, `Compteur Intro` était à l'onduleur (la nuit, −80 %
  par rapport aux lots) et `Compteur PV` ne mesurait qu'une partie du champ ;
  depuis, `Compteur Intro` = raccordement du bâtiment et `Compteur PV` =
  sortie AC de l'onduleur, décharge de la batterie comprise. Bilan
  d'octobre : −6,9 % par rapport aux lots.
- **`Solaire & Batterie` d'Arlopy est un calcul de Loxone** (lots − import +
  export, à 0,01 kWh près chaque heure, 38 kWh la nuit sans soleil ni
  batterie) : jamais la production. Production d'Arlopy = `Compteur PV`
  (décision de l'utilisateur).
- **Batterie d'Arlopy** : `total` = décharge, `totalNeg` = charge ; octobre
  28,6 kWh de pertes (7,8 %). Batterie côté continu de l'onduleur hybride
  (elle reçoit plus que ce que sort `Compteur PV` pendant la charge) : ses
  pertes sont en amont de `Compteur PV`, rien à ajouter.
- **Écart bâtiment − lots d'Arlopy (91 kWh en octobre, 6,9 %)** : environ
  24 W permanents la nuit (vraie consommation en amont des lots : veille
  de l'onduleur, local technique) ; le reste n'apparaît que quand
  l'onduleur produit (~5 % de `Compteur PV`) : surestimation de ce compteur
  (son index s'écarte de sa propre puissance, les autres non) ou charge
  alimentée seulement en production. À vérifier sur place.
- **Arlopy facturé sur les compteurs des lots** dans les classeurs du
  02.11 (recalcul RCP), l'écart bâtiment − lots versé aux Communs (réseau et
  solaire séparément, décision de l'utilisateur : consommation du
  bâtiment) ; plus sur Réseau + Solaire du Miniserver : ces
  séries répartissent l'écart sur les zones (+8,8 % en octobre, plus de
  réseau facturé que d'import mesuré). L'application facture encore ces
  séries (l'audit ne compare pas leur total aux lots) : à décider.
- **La Calbasse** : aucun historique avant le 14.10 sur le Miniserver
  (malgré `activeSince` au 01.10, début du fichier mensuel). Accord avec le
  client (02.11) : octobre décompté à partir de la pose du compteur de
  production (14.10 16 h), rien avant ; `Commun` lu depuis son premier
  relevé (15.10 9 h).
- **Horizon** : production = `Compteur PV PPE` + `Compteur PV garages`
  (`billing.PV_CHAMPS_RE`, `historique._production_repli`,
  `pickProductions` dans `dayBalance.ts`) ; son `Compteur PV` ne servira que
  plus tard et est écarté de `billing.candidats_production` tant que les
  deux champs existent.
- **Aperçu du jour** : `Réseau` vaut `Grid` pour les parts par zone
  (`GRID_ZONE`) ; La Calbasse est écartée comme Sequoia de `usesZoneSplit`
  (ses `APPxx Réseau / Solaire` sont faux).
- **La Calbasse, chauffage en Wh** malgré l'unité `kWhth` (APP37 +401 000 en
  17 jours) : divisé par 1 000 dans les classeurs de ce jour seulement ;
  l'application affiche encore 1 000 fois trop. À corriger dans Loxone
  Config.
- Méthodes ponctuelles des classeurs (pas dans l'application) : Arlopy
  septembre = compteur du lot × proportion des séries du Miniserver du 01.09
  au 21.09 2 h, puis recalcul RCP ; comparabilité d'Arlopy jugée depuis
  le recâblage. La Calbasse octobre = du 14.10 16 h au 31.10. La page
  `/decompte` ne fait pas ces découpages (voir les fichiers d'écarts).
- **Sequoia** : le recalcul RCP heure par heure n'attribue pas aux lots le
  solaire stocké dans la batterie (405 kWh en septembre, 492 en octobre).
  `Production Solaire` a de nouveau des Statistics jusqu'au 02.11 (3 %
  d'écart avec `Solaire` en octobre). À décider.

## Décomptes Horizon sept.-oct. — 2026-11-04

Demande de l'utilisateur (revient sur « pas de décompte pour Horizon ») :
`docs/decomptes-2026-09-10/decompte-Horizon-2026-09.xlsx` et `…-10.xlsx`,
onglet Électricité seul, prix vides. Script ponctuel (pas dans
l'application, qui ne sait toujours pas décompter Horizon). Décisions de
l'utilisateur :

- **Compteurs Q125 inversés** : « Compteur Alimentation **Export** Q125 » =
  achat au réseau (la nuit, 1,02 × la consommation des lots), « **Import**
  Q125 » = injection. **Oiken ignoré** (~51 × la consommation la nuit, sans
  rapport constant).
- Production **nette** : `Compteur PV PPE` + `Compteur PV garages`, en
  `totalNeg` (production) − `total` (consommation propre, ~50 kWh/mois).
- Bilan : achat + production nette − injection = lots + Commun à −0,1 %
  (sept. 5 716,93 contre 5 722,52 ; oct. 6 949,36 contre 6 955,93).
- RCP heure par heure sur le compteur de chaque lot (APP1-15, APP17
  Bureau ; **pas d'APP16**, normal) et du Commun ; écart bâtiment − zones
  imputé aux Communs (réseau +18 / +45, solaire −24 / −52 kWh).
- Résultat : sept. 5 716,94 kWh (réseau 2 645,91, solaire 3 071,03) ;
  oct. 6 949,35 (réseau 4 710,05, solaire 2 239,30). Le Commun pèse plus
  de la moitié (2 462 / 3 659 kWh), en forte hausse en octobre.

## La Calbasse, décompte de mise en service et corrections Loxone — 2026-11-10

**Décompte du 01.11 00:00 au 10.11 09:00** (mise en service officielle,
demande de l'utilisateur) :
`docs/decomptes-2026-11/decompte-La_Calbasse-2026-11-01_au_2026-11-10-09h.xlsx`,
vue client, prix vides. Script ponctuel (scratchpad de la session), pas
dans l'application.

- Électricité : bâtiment = import 1 554,36 + PV 602,27 − injection 7,92 =
  2 148,72 kWh ; zones 2 122,54 (−1,2 %). Répartition recalculée (séries
  `APPxx Réseau / Solaire` rejetées), écart bâtiment − zones versé aux
  Communs (réseau +28,22, solaire −2,05).
- Chauffage 2 478 kWh th : index ÷ 1 000 (registres en Wh). APP36 lu sur
  `actual` ; APP41 (111,6) et APP48 (82,4) **estimés** par la puissance
  intégrée × k = 1,0496 (rapport index / puissance intégrée sur 11 lots).
  APP41 : le registre de 366 kWh th est l'index depuis la pose. Eau chaude
  12,743 m³.
- La fin de période est exclusive dans `periodes_plage` : pour inclure le
  relevé de 09:00, passer 09:00 + 1 s. (Plus nécessaire depuis le
  2026-12-01 : `reading_delta` lit l'index de fin à la borne même, voir
  « Index de fin à la borne ».)

## Index de fin à la borne — 2026-12-01

`billing.reading_delta` lisait l'index de fin au dernier relevé avant
`end_ts - 1`, celui de début au dernier relevé à `start_ts` ou avant :
l'intervalle entre le dernier index d'un mois et minuit n'était dans
aucun mois. Il valait un quart d'heure avec les Statistics actuelles,
une heure entière sur les mois où le Miniserver n'avait qu'un index par
heure (Arlopy, Rez Jardin, février : 4,95 kWh), et l'heure de la relève
de compteur de production (Sequoia, 10.09 de 14 h à 15 h : 22,66 kWh).
Les deux index se lisent désormais à la borne ou avant (la détection de
rupture inclut aussi la borne) : la somme des mois est égale à l'écart
d'index de la période entière (vérifié sur janvier-octobre 2026 à
Sequoia). Sur la base de prod, au 2026-12-01, aucune lecture n'apparaît
ni ne disparaît ; Sequoia +28,7 kWh d'électricité sur 242 lectures,
Arlopy +21,3 kWh. Référence `reference_decompte.json` mise à jour
(index de fin à 00:00 au lieu de 23:00).

**Diagnostic de la RCP Loxone** (rejeu du programme PicoC de
l'utilisateur, `docs/RCP_LOXONE.md`) : entrées virtuelles plafonnées à 100
(maximum par défaut) ; APP37 Solaire et APP47 Réseau figés (lecture
interne du bug du 26.10) ; APP46 Réseau, COMMUNS et PAC sans valeur
(probablement le même plafond) ; pas de statistique sur APP49 Réseau ;
solaire Loxone 6 à 15 % trop haut (AI3 probablement incomplète).
Liste des corrections : `docs/modifications-loxone-calbasse-2026-11.md`.

**PAC** : sur le terrain, la PAC (et le Boiler) sont derrière les communs,
mais le compteur `Commun` ne mesure pas la PAC (01-10.11 : Commun 178 kWh,
PAC 1 290 ; Commun 0,81 kWh/h PAC en marche, 0,57 PAC arrêtée ; le bilan
ne boucle qu'avec les deux). Les deux restent des lignes séparées et dans
AI3 ; pas de « Communs net ». `Boiler` est un compteur de chaleur.

**Fait par l'utilisateur dans Loxone Config (avant le 2026-11-24, date et
heure de l'enregistrement non communiquées)** : compteurs de chaleur
remplacés, 34 compteurs virtuels RCP remplacés, maximum des entrées
virtuelles relevé, statistique du chauffage d'APP39 activée. **Rien n'a
encore été vérifié dans les données.**

Reste à faire / à vérifier :

- Obtenir la date et l'heure de l'enregistrement de la config.
- Wh → kWh fait dans les capteurs MBus (pas seulement les blocs neufs) ?
- APP48 chauffage (registre vide), statistique du Boiler (arrêtée au
  02.11), statistique d'APP49 Réseau et des 34 blocs neufs.
- APP46 Réseau, COMMUNS, PAC : alimentés depuis le relèvement du maximum ?
- AI3 = les 17 compteurs (AQ5 ≈ Σ Txt2 des deux programmes).
- Côté application : nouveaux blocs de même nom que les anciens (deux
  séries par libellé : choisir selon la période, sans « compteur
  ambigu ») ; rejeu de la RCP contre les nouvelles séries après 24 h ;
  date de validité du chauffage de La Calbasse (comme
  `BUANDERIE_VALID_FROM`) à l'heure de l'enregistrement.
- **Enregistrement de la config : le 20.11.2026 à 15:13:19** (trouvé
  dans les Statistics le 2026-11-24) : tous les compteurs de chaleur
  repartent de 0, en kWh (avant : Wh). Pris en compte par
  `CHAUFFAGE_EN_WH_JUSQU_AU` (dette technique, voir le backlog).
- Relevé dans les données le 2026-11-24 : **APP43 Chauffage reste à 0
  depuis le 20.11** ; APP48 a un nouveau compteur (nouvel UUID, Statistics
  depuis le 20.11 14:58, rien avant) et l'ancien s'arrête le 10.11 ;
  APP36 (+111 kWh th) et APP41 (+366 kWh th, index depuis la pose) sautent
  le 10.11 à 9 h 30 (correction des registres). **Corrigé le même
  jour** : tous les compteurs de chaleur sont figés du 10.11 vers 9 h
  au 20.11 (pas seulement APP36 / APP41) ; avant le 10.11, l'index
  d'APP36 était sur sa sortie `actual`. Novembre se répartit grâce aux
  index M-Bus (voir la dette technique du backlog).
- La note « Sous réserve » de la PAC (`RESERVES_ZONES`, `reserves`) est
  retirée le 2026-11-24 (démentie par les mesures du 10.11). Décisions
  en attente : refaire le décompte du 01-10.11 avec la
  règle exacte du PicoC (résiduel en réseau des Communs) ; relevé physique
  du chauffage d'APP48.

## Accès Loxone Cloud bloqué, fiabilité de la collecte — 2026-11-24

Entre le 11 et le 24.11, l'annuaire Loxone
(`dns.loxonecloud.com/?getip`) a répondu **418** pour les quatre sites :
« Access through Loxone Remote Connect is only possible with the Loxone
App or Loxone Config ». Connexion refusée, `/health` du VPS en
`degrade`. L'accès HTTP est rouvert le 2026-11-24, sans garantie qu'il le
reste. Le décompte se rattrape seul (synchro Statistics) ; les courbes
(`readings_hourly`) du trou demandent `backfill_statistics.py --since`
sur chaque site (pas encore fait).

**Plan proposé à l'utilisateur, à faire après la page Paramètres** :

1. **Deux chemins d'accès par site** : tunnel WireGuard en principal,
   cloud Loxone en secours. Un Raspberry Pi (ou un routeur avec WireGuard)
   par site, **simple passerelle, pas collecteur** (le VPS reste l'unique
   collecteur, une seule base). Le VPS est le point central (port UDP dans
   ufw), le Pi s'y connecte de lui-même (traverse NAT et CGNAT, rien
   d'ouvert chez le client) et redirige un port vers l'IP fixe du
   Miniserver (réservation DHCP) : deux sites au même `192.168.1.x` ne se
   gênent pas. Tunnel limité au port HTTP du Miniserver, compte Loxone en
   lecture seule, Pi sur Ethernet avec carte industrielle ou système en
   lecture seule. Routage Docker du conteneur `api` vers le tunnel à
   valider. Premier site : La Calbasse. Environ 100-150 CHF par site.
2. **Bascule automatique dans le code** : liste `acces:` par miniserver
   dans `config.yaml` (ordre de préférence), essayée par `client_for`,
   poll et synchro Statistics ; l'ancienne forme `host`/`port` reste
   valable. Chemin utilisé affiché sur la page Communication.
3. **Rattrapage automatique** de `readings_hourly` après un trou de plus
   d'une heure (aujourd'hui manuel).
4. **Contrôle** : signaler tout compteur du décompte sans Statistics
   (oubli constaté sur APP39 Chauffage et APP49 Réseau).
5. **Alertes** : confirmer le moniteur UptimeRobot sur `/health` (créé le
   03.11, jamais vérifié) ; alerte quand un site passe sur son chemin de
   secours.

Questions ouvertes : durée de conservation des Statistics sur la carte SD
des Miniservers (limite d'une coupure rattrapable) ; Pi ou routeur
WireGuard selon le matériel de chaque site ; accord des clients et de
l'installateur pour poser un appareil sur leur réseau.

## Buanderie déduite des Communs — 2026-12-01

Constat de l'utilisateur : chaque lot payait sa buanderie (cycles + kWh
au prix réseau) et les Communs payaient les mêmes kWh. Vérifié sur les
données : la buanderie passe par le compteur `Communs` (octobre, 88
heures de machines, Communs − PAC toujours au moins égal à M1-M6).

- `decompte._deduire_buanderie`, après la synthèse du bâtiment : la somme
  des `CEnergieAppXX` (`billing.compteurs_buanderie`) est retirée de la
  **part réseau** des Communs (les lots la paient au prix réseau ; le
  solaire n'est touché que si le réseau ne suffit pas), depuis
  `BUANDERIE_VALID_FROM`. `buanderie_deduite` et une alerte sur la
  période. Un relevé CEnergie manquant laisse les Communs vides.
- Seule la part attribuée par badge est déduite : M1-M6 consomment 20 à
  25 % de plus (veille, usage sans badge), qui reste aux Communs.
- Le bilan, l'audit et la synthèse du bâtiment (`batiment`, historique
  mensuel) gardent la consommation réelle. La somme des zones (KPI de la
  page, total « immeuble » de l'onglet Électricité, taux d'autoproduction
  du classeur) n'inclut plus la buanderie : elle est dans sa colonne.
- Les `CEnergie` sont synchronisés avec l'électricité
  (`series_du_decompte`, même sans `postes`).
- Sequoia : 15,97 kWh (17-31.07), 40,07 (août), 34,70 (sept.), 44,03
  (oct.), 46,19 (nov.). Octobre : Communs 445,25 → 432,81 CHF TTC.
- M1-M6 ne sont pas arrêtés (relevés du poller jusqu'au 01.12) : leurs
  Statistics s'arrêtent au 02.11 parce qu'ils ne sont pas des séries du
  décompte (seul le backfill manuel les avait importées).

## Remarques de fiabilité réservées à l'admin — 2026-12-02

Décision de l'utilisateur, dans la suite de « Méthode des parts réservée
à l'admin » (2026-10-29) : un `user` ne voit aucune remarque sur la
fiabilité du décompte. Pour lui, sur `/decompte` : plus de bandeau
(« Relevés pas à jour », « Des relevés manquent sur … »), plus
d'encadré « Relevés incomplets » sous le tableau ni de confirmation
« Établir le décompte en l'état » avant le téléchargement, plus
d'alertes au survol du badge « données ». Dans le classeur (paramètre
`admin` de `build_decompte_workbook` / `export_csv_lignes`, ex-`methode`) :
plus de section « Relevés incomplets » (Électricité, Chauffage, Eau chaude,
Buanderie) ni « Points d'attention » (index identiques). Restent visibles
pour tous : la colonne État (« données incomplètes »), les explications
de lecture (case vide ≠ zéro, buanderie, PAC, montants HT). L'API renvoie
toujours tout ; la référence (prise en admin) est inchangée.

## Accès cloud Loxone fiabilisé — 2026-12-02

Sequoia est resté muet sur le VPS de 3 h 30 jusqu'en fin de matinée,
alors que le Miniserver répondait (structure et websocket OK depuis le
Mac, 442/442 points en 2 s). Constats : le port publié par l'annuaire
change souvent (53581, 44868, 23095 en un quart d'heure) ; l'annuaire
limite les appels trop fréquents (481, et 418 en novembre) ; le client
l'interrogeait à chaque construction (chaque poll, chaque minute, pour
chaque site, plus la synchro et la courbe du jour) et, en cas de refus,
retombait sur le port du yaml, fermé. Logs du VPS non consultés (pas
d'accès SSH depuis la session) : cause la plus probable, pas prouvée.

- `loxone/acces.py` : port publié **mémorisé** et réutilisé tant
  qu'aucune connexion n'échoue ; un échec (`LoxoneConnexionError` dans
  `LoxoneClient._get`, ou erreur websocket dans le poller) l'invalide et
  la résolution suivante réinterroge l'annuaire. Annuaire qui refuse :
  pauses de 2, 5, 10 puis 30 min (`ANNUAIRE_PAUSES_S`), dernier port connu
  plutôt que celui du yaml. `client.acces_source` dit d'où vient le port.
  `resolve_cloud_endpoint` reste, il passe par `acces.resoudre`.
- Poller : un poll dont le port **mémorisé** est refusé est repris une
  fois tout de suite, si l'annuaire donne un autre port. Après un échec,
  le site est réessayé au bout de 1, 2, 5 puis 10 min (`POLL_PAUSES_S`,
  jamais avant le cycle suivant), les autres sites continuent normalement.
- État en mémoire du processus (le poller et l'API tournent dans le même),
  vidé au redémarrage.
- `/api/collecte` : par site, `echec_depuis_ts` (début de l'échec de
  communication en cours, sinon null). Page Communication : une seule
  ligne « Échec de communication depuis le …, nouvel essai
  automatique. ». **Décision de l'utilisateur (2026-12-02) : ni cause, ni
  disponibilité, ni historique des interruptions** (cela retire de la
  crédibilité au système) ; le détail reste dans le log du serveur.
- `scripts/diagnose_websocket.py` et `diagnose_auth.py` prennent le port
  résolu (ils testaient le port du yaml et annonçaient un échec à tort).
- Le 2026-12-02, un `app.py config.yaml` tournait aussi sur le Mac
  (lancé à 9 h 29) : deux collecteurs, à éviter (voir en tête de fichier).

## Flag « hors-décompte » dans le nom — 2026-12-22

Nouveau site **Bec-de-Bosson** (APP001, APP101, APP102, APP201, APP301,
Communs) : un appartement a plusieurs zones de chauffage, d'eau chaude ou
d'eau froide (« APP201 Eau chaude zone 1 » à « zone 3 ») et un compteur
de somme (« APP201 Eau chaude »). Seule la somme doit être décomptée.

Décision de l'utilisateur : le flag `hors-décompte` peut aussi être écrit
**dans le nom du compteur** (n'importe où), en plus de la catégorie
(« Catégorie Loxone hors-décompte », 2026-10-28). Raison : changer la
catégorie déplace le compteur dans l'app Loxone, ce qui n'est pas
toujours possible ; le client voit le nom d'affichage.
`classification.est_hors_decompte(category, label)` : même tolérance
(casse, accents, espaces, tirets, deux fautes de frappe, recherche dans
une partie du libellé). Appelé par `billing.series_du_decompte` et
`GET /api/series`. Aucun faux positif sur les 737 libellés de la copie
de prod du 30.10. Simulation sur la structure de Bec-de-Bosson : un seul
compteur de chauffage et d'eau chaude par appartement.

Au 2026-12-22, la structure lue sur le Miniserver (sauvegardée à 12:08:10)
ne porte encore le flag sur aucun compteur : à revérifier une fois
l'enregistrement fait. L'eau froide n'est pas dans le décompte.

## Communs de La Calbasse = « Communs » − « PAC » — 2026-12-22

L'ancien « Commun » de La Calbasse (UUID `21747053`, sous-compteur des
Communs hors PAC) a quitté la structure le **11.11 à 10:30**. Le décompte
le lisait encore : novembre affichait **194,69 kWh** (relevé de fin du
11.11, alerte « relevé de fin vieux de 19 j » visible du seul admin) au
lieu de **442,2 kWh**, ligne pourtant « facturable ».

Topologie donnée par l'utilisateur : « Communs » (`217238be`) est le
compteur physique, **parent de la PAC**. Ses Statistics vont du 14.10.2026
14:45 à aujourd'hui, sans baisse ; Communs − PAC = 192,0 kWh du 01.11 au
11.11 10:30 (ancien Commun : 194,7). « Communs sans PAC » (virtuel, pour
l'app Loxone, depuis le 20.11 15:54) **n'est pas fiable** : +1,1 à +1,5
kWh par jour sur Communs − PAC jusqu'au 05.12, puis +0,1 à +0,5, et
**+468 kWh le 07.12**. Décision de l'utilisateur : peu importe le
compteur, le décompte doit être juste.

- `billing.compteurs.COMMUNS_PARENT_DE_PAC` (site → libellés du parent et
  de la PAC, La Calbasse seulement) : la ligne Communs lit « Communs »
  avec `moins` = « PAC », le mécanisme de Sequoia (`decompte._lecture_zone`,
  `repartition.deltas_compteur`). La ligne PAC ne change pas. L'ancien
  « Commun » et « Communs sans PAC » ne sont plus lus (`ambigus` vidé).
  Les Statistics de « Communs » s'importent à la synchro suivante, depuis
  le début de leur historique.
- Aperçu du jour (`dayBalance.ts`) : à La Calbasse, la PAC n'est plus
  ajoutée (elle est dans « Communs »), et `sans pac` n'est jamais
  additionné (avant : PAC et Communs comptés deux fois).
- Le tableau « Convention de nommage » (2026-10-26) est dépassé pour
  `Commun` et `PAC` de La Calbasse.
- Matériels liste encore les compteurs retirés de Loxone (dernier nom,
  dernier index) et les hors-décompte : à décider.
- **Bec-de-Bosson, décompte électrique pas prêt** (simulation sur la
  structure) : la zone Communs n'a aucun compteur de consommation (seul
  « Commun sans PAC », ignoré), « Boiler » (Energie, kWh) n'est dans aucune
  ligne, `Compteur PAC Réseau / Solaire` ne sont pas reconnus comme parts
  de la PAC. À voir avec l'utilisateur.

## Prochaine étape prévue

Mis à jour le 2026-12-02. Déployé sur le VPS ce jour (jusqu'à l'accès
cloud fiabilisé et aux remarques réservées à l'admin), backfill des
courbes du 10/11.11 fait par l'utilisateur sur les quatre sites. Fait
depuis : site sans compteur de PAC (Arlopy, Horizon) sans message
« Pas de compteur de PAC » ; spinners de `/decompte` validés par
l'utilisateur ; `backfill_statistics.py` et `fetch_statistics_sample.py`
sans `datetime.utcfromtimestamp()` (déprécié en Python 3.12, avertissement
dans l'image).

1. **Sauvegarde du VPS lancée à la main en échec** (2026-12-02, à voir
   plus tard) : `./deploy/backup.sh` répond « Error: database is
   locked ». Le cron de 2 h 30, lui, produit une sauvegarde chaque jour
   depuis le 18.11 (constat de l'utilisateur). Piste : `.backup` SQLite
   qui ne prend pas le verrou face au poller / à la synchro en écriture
   (WAL), à essayer avec `.timeout` (busy_timeout) dans la commande
   sqlite3 du script, ou `VACUUM INTO`.
2. **Vérifier en compte `user`** sur la prod : les remarques de
   fiabilité de la page web sont bien masquées (vérifié par l'utilisateur
   le 2026-12-02) ; **reste le classeur et le CSV du décompte**.
3. **La Calbasse, APP43** (laissé de côté pour l'instant) : compteur M-Bus bloqué à 245 kWh th depuis le
   10.11 (22 kWh th comptés en novembre, alerte « à vérifier »).
   L'utilisateur demande si le locataire est parti et le chauffage
   coupé : garder les 22 kWh ou estimer.
4. **La Calbasse, décompte de novembre** : à établir (APP41 et APP48
   estimés, voir la dette technique du backlog), puis retirer cette dette
   technique.
5. Sequoia : ligne Wallbox dès que `Wallbox Energizähler` bouge ;
   `Communs sans PAC` en `hors-décompte` (pas `PAC déjà mesuré`).
   **RCP Loxone et part solaire corrigées dans Loxone Config** (annoncé
   par l'utilisateur le 2026-12-02, date de la correction non précisée,
   pas encore vérifié dans les données) : l'audit de `repartition.py`
   juge chaque mois ; un mois propre repasse seul sur les séries du
   Miniserver s'il respecte `SEUIL_ECART_SOLAIRE_PCT` (5 %). À vérifier
   sur décembre.
6. Arlopy : l'application facture encore Réseau + Solaire du Miniserver,
   les classeurs du 02.11 les compteurs des lots (à décider).
7. Fiabilité de la collecte (section du 2026-11-24 : WireGuard, bascule,
   rattrapage automatique des courbes) et vérifications de La Calbasse
   (section du 2026-11-10).
8. Finir le déploiement : test de restauration (`~/restore-test`),
   UptimeRobot, phase G.
9. La liste numérotée de l'utilisateur : renommage des sites dans Loxone
   Config (point 12), installateur (point 11), liaison de compteurs
   (point 1).

## Commandes utiles

Backend et frontend sont deux process séparés (voir "Backend 100% API" --
Flask ne sert plus aucune page, `frontend/` est une SPA autonome qui parle
à l'API en HTTP). Depuis le "Nettoyage de la structure du backend"
(2026-09-24), tout le code Python + sa config + ses données vivent sous
`backend/` (le venv, lui, reste à la racine du repo -- voir cette section
pour le détail) : les commandes ci-dessous supposent qu'on est entré dans
`backend/` (`cd backend`), sauf mention contraire explicite.

```bash
# Setup backend (venv à la racine du repo, PAS dans backend/)
python3 -m venv .venv && source .venv/bin/activate
pip install -r backend/requirements.txt
pip install -e backend    # le paquet loxone_collector (src/), obligatoire
cd backend
cp config.example.yaml config.yaml && cp .env.example .env   # puis éditer
# puis générer SECRET_KEY dans .env (voir .env.example) :
python3 -c "import secrets; print(secrets.token_hex(32))"

# À partir d'ici, on est dans backend/ (cd backend fait ci-dessus)

# Créer un compte (requis pour se connecter -- pas d'inscription en ligne)
python3 scripts/create_admin_user.py config.yaml

# Setup frontend (une fois -- depuis la racine du repo, pas backend/)
npm --prefix ../frontend install    # si on est dans backend/
# ou, depuis la racine : npm --prefix frontend install

# Diagnostic connexion Loxone
python3 scripts/diagnose_auth.py config.yaml

# Diagnostic websocket (lecture live à distance) -- MS-Arlopi/MS-PPE-Horizon/
# MS-PPE-Sequoia vivent tous dans le config.yaml unique de prod.
# Le collecteur (LoxoneClient) relit le port HTTPS via dns.loxonecloud.com
# pour tout hôte *.dyndns.loxonecloud.com ; le port du yaml n'est qu'un repli.
python3 scripts/diagnose_websocket.py config.yaml MS-Arlopi 8

# Diagnostic historique Statistics (SD card Loxone)
python3 scripts/check_statistics.py config.yaml MS-Arlopi

# Backfill de l'historique Statistics (dry-run d'abord, puis sans --dry-run).
# --since comble un trou de collecte (horaire, n'écrase pas le poller).
python3 scripts/backfill_statistics.py config.yaml MS-Arlopi --dry-run
python3 scripts/backfill_statistics.py config.yaml MS-Arlopi --since 2026-09-24

# Lancer le backend sur le Mac : démo seulement. La prod tourne sur le VPS,
# jamais `python3 app.py config.yaml` ici (deux collecteurs).
python3 app.py config.demo.yaml    # API de démo, données synthétiques

# Sur le VPS (ssh ubuntu@179.237.66.11), depuis /srv/loxone-collector :
#   git pull && docker compose up -d --build     # mise à jour
#   docker compose logs -f api                   # polls, synchro Statistics
#   docker compose exec api python scripts/backfill_statistics.py config.yaml <site> --since <jour>

# Démo / test sans Loxone réel
python3 scripts/seed_demo_data.py config.demo.yaml && python3 app.py config.demo.yaml

# Dev frontend avec rechargement à chaud, en parallèle du backend -- depuis
# la racine du repo (pas backend/) ; proxy /api + /health vers Flask (voir
# frontend/vite.config.ts, VITE_API_PROXY_TARGET dans frontend/.env.local
# pour changer la cible)
npm --prefix frontend run dev       # http://localhost:5173

# Build frontend (prod) -- produit frontend/dist/, à déployer comme un
# site statique (nginx/Caddy/CDN...), indépendamment du backend
npm --prefix frontend run build
npm --prefix frontend run preview   # tester ce build localement (avec proxy API)

# Maintenance DB (mensuel, manuel) -- depuis backend/
python3 scripts/vacuum_db.py config.yaml

# Serveur de prod (waitress, un seul process), depuis backend/ -- le
# déploiement VPS Docker est décrit dans docs/plan-docker-vps.md
python3 -m loxone_collector.serve config.yaml

# Déploiement frontend : servir frontend/dist/ (fichiers statiques) via
# n'importe quel serveur web, en configurant un fallback SPA (toute route
# inconnue -> index.html, nécessaire avec vue-router en mode history) et
# un reverse proxy de /api + /health vers le backend -- voir
# docs/plan-installation-auth-frontend-docker.md pour le détail (Caddy).
```
