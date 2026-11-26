
# Plateforme de vote

Ce dépôt contient tout le code source de la plateforme de vote de l'univers associatif de Centrale Lille.

Il permet d'assurer la gestion des élections pour :
- le BDA, le BDE, le BDS et le BDI
- le CA élèves 

Cette plateforme a été initialement développée en 2020 par Jean-Baptiste Caplan (promo 2021). 
Elle tire profit de l'unification des services web de Centrale Lille Associations, notamment en s'appuyant sur le service d'authentification fourni par la plateforme web principale de Centrale Lille Associations.  


## Installation

### Installation des dépendances

Le projet utilise [uv](https://docs.astral.sh/uv/) (Python 3.14, dépendances dans `pyproject.toml`, versions figées dans `uv.lock`) :
```shell script
uv sync                    # crée .venv avec les dépendances (dev comprises)
uv add <paquet>            # ajoute une dépendance
uv lock --upgrade          # met à jour les dépendances
```

### Configuration du projet

Avant de lancer le projet, il faut mettre en place la configuration dans ``cla_votes/settings/settings.ini`` en vous appuyant sur le modèle ``settings.sample.ini`` :
```
[settings]
; Project
SECRET_KEY=random_string
ALLOWED_HOSTS=host1,host2,...

; Email
EMAIL_HOST=
EMAIL_LOGIN=
EMAIL_PASSWORD=

; DATABASE
DATABASE_HOST=
DATABASE_PORT=
DATABASE_USER=
DATABASE_PASSWORD=
DATABASE_NAME=

; CLA (OpenID Connect)
CLA_ISSUER=https://centralelilleassos.fr/auth
CLA_CLIENT_ID=
CLA_CLIENT_SECRET=
```

Prenez soin dans la configuration du projet de bien sélectionner l'environnement de développement (`cla_votes.settings.development`) ou de production (`cla_votes.settings.production`) :
- En définissant une variable d'environnement (par défaut l'environnement de production est utilisé) :
```shell script
DJANGO_SETTINGS_MODULE=cla_votes.settings.development
```
- Directement dans le fichier ``manage.py``
```python
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "cla_votes.settings.development")
```

### Initialisation et mise à jour

Une fois configuré, le projet doit être initialisé. Ce processus correspond à la création des tables dans la base de données ainsi que la préparation des ressources statiques.

Ce processus doit être répété à chaque mise à jour pour que les modifications soient effectivement déployées.

Voici les commandes correspondantes :
 ```shell script
# Mise à jour de la base de données (les migrations sont versionnées : ne jamais lancer
# makemigrations sur le serveur, seulement en développement, puis les commiter)
uv run manage.py migrate
# Déploiement des ressources static
uv run manage.py collectstatic
```

### Déploiement

La production tourne sous Coolify avec le `Dockerfile` (Python 3.13, Django 5.2 LTS, gunicorn, WhiteNoise) ;
`entrypoint.sh` applique les migrations et collecte les statiques au démarrage.
Les réglages sont lus dans les variables d'environnement (`cla_votes.settings.coolify` / `staging`).

### Authentification (OpenID Connect)

La connexion passe par le fournisseur OIDC de CLA (flux *authorization code* + PKCE S256), via
[Authlib](https://docs.authlib.org/). Dans l'admin de CLA, l'application doit être déclarée avec :
- **Redirect uris** : `https://<domaine des votes>/auth/callback`
- **Post logout redirect uris** : `https://<domaine des votes>/` (la déconnexion des votes déconnecte aussi de CLA)
- les scopes `openid profile email cla` (`cla` donne la promo et le cursus, nécessaires au droit de vote)

Variables : `CLA_ISSUER` (`https://centralelilleassos.fr/auth`), `CLA_CLIENT_ID`, `CLA_CLIENT_SECRET`.
`sub` est l'identifiant de l'ancien SSO : les comptes existants sont retrouvés sans migration.

### Qualité du code et tests

```shell script
uv run ruff check --fix && uv run ruff format   # lint + formatage
uv run ty check                                  # typage
uv run manage.py test                            # tests, sur MySQL (droit de créer la base test_<DATABASE_NAME>)
```

## Secret et vérifiabilité du vote

Trois tables, sans aucun lien entre elles (clés primaires aléatoires, pas d'horodatage) :
- l'**émargement** (`VoteUser` de chaque app) : *qui* a voté. Une contrainte d'unicité en base empêche de voter deux fois ;
- le **bulletin** (`cla_public.Ballot`) : *ce qui* a été voté, une ligne par voix (une procuration de 3 personnes = 3 bulletins) ;
- le **reçu** (`cla_public.Receipt`) : un code aléatoire remis à l'électeur (ex. `3f9a-0c41-b7e2-d815`).

Les trois sont écrits dans la même transaction (tout ou rien). Après la proclamation des résultats (BDX : date de
publication ; CA et votes personnalisés : case « Publier les bulletins » dans l'admin), la page `/bulletins/<scrutin>`
publie séparément la liste des reçus et celle des bulletins, avec un recomptage, un export JSON et une empreinte SHA-256.
Chacun peut vérifier que :
1. son reçu est publié, donc que son bulletin a été compté ;
2. il y a autant d'émargements, de reçus et de bulletins (aucun bulletin ajouté ni retiré) ;
3. le résultat correspond aux bulletins (pour le CA en Condorcet : méthode de Schulze, cf. `cla_ca.models.schulze`).

Comme le reçu n'est relié à aucun bulletin, il ne dit pas pour qui l'électeur a voté : il ne peut pas servir à vendre
sa voix. En contrepartie, l'électeur ne peut pas vérifier lui-même le *contenu* de son bulletin, seulement sa présence.

Limites : un administrateur de la base qui observe les écritures en direct pourrait corréler les trois tables ;
le vote à distance ne protège pas de quelqu'un qui regarde par-dessus l'épaule ou à qui l'on prête son compte CLA.
