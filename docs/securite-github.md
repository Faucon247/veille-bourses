# Sécuriser ses dépôts GitHub : la liste à cocher

Valable pour tous tes dépôts. Compte 15 minutes la première fois.

## 1. Le compte (une fois)

Va dans **Settings** (ta photo en haut à droite) :

- [ ] **Password and authentication** : active la double authentification. Préfère une **passkey** ou une application (Google Authenticator, Microsoft Authenticator) au SMS. Garde les codes de secours hors de ton téléphone.
- [ ] **Sessions** : déconnecte les appareils que tu ne reconnais pas.
- [ ] **SSH and GPG keys** : supprime les clés que tu n'utilises plus.
- [ ] **Developer settings → Personal access tokens** : supprime les vieux jetons. Pour les nouveaux, choisis des jetons *fine-grained*, limités à un dépôt et avec une date d'expiration.
- [ ] **Applications** (onglets *Authorized OAuth Apps* et *Installed GitHub Apps*) : retire les accès que tu ne reconnais pas.

## 2. Chaque dépôt

Dans le dépôt : **Settings → Advanced Security** (ou *Code security*, selon l'interface).

- [ ] **Dependabot alerts** et **Dependabot security updates** : activer.
- [ ] **Secret scanning** et **Push protection** : activer (déjà fait sur veille-bourses).
- [ ] **Private vulnerability reporting** : activer, pour qu'on puisse te signaler une faille sans la rendre publique.
- [ ] **CodeQL analysis → Default setup** : activer sur les dépôts qui contiennent du code (gratuit sur un dépôt public).

**Settings → Actions → General** :

- [ ] *Workflow permissions* : choisir **Read repository contents and packages permissions**. Le workflow de veille demande lui-même le droit d'écriture dont il a besoin.
- [ ] Décocher **Allow GitHub Actions to create and approve pull requests**.
- [ ] *Fork pull request workflows* : **Require approval for all external contributors**.

**Settings → Rules → Rulesets → New branch ruleset**, nommé « Protéger main », cible *Default branch*, statut *Active* :

- [ ] Cocher **Restrict deletions** et **Block force pushes**.
- Ne coche pas « Require a pull request before merging » sur veille-bourses : le robot de veille ne pourrait plus enregistrer les bourses chaque matin.

**Settings → General** :

- [ ] Cocher **Automatically delete head branches** (supprime les branches après fusion).

**Settings → Pages** :

- [ ] Cocher **Enforce HTTPS**.

## 3. Les bonnes habitudes

- Ne mets jamais de mot de passe, de clé d'API ou de jeton dans un fichier du dépôt, même privé. Utilise **Settings → Secrets and variables → Actions**.
- Méfie-toi des e-mails « GitHub » qui demandent de te reconnecter : vérifie toujours que l'adresse est bien `github.com`.
- Un dépôt public est visible par tout le monde, historique compris. Si un secret y a été poussé, révoque-le tout de suite : le supprimer du fichier ne suffit pas.

## Ce qui est déjà fait dans ce dépôt

- Le workflow n'a aucun droit par défaut, sauf l'écriture du contenu pour enregistrer les bourses, et il s'arrête au bout de 15 minutes.
- Les actions utilisées sont épinglées sur un commit précis. Dependabot propose leurs mises à jour chaque mois.
- La collecte n'accepte que des flux `https` de 5 Mo au plus.
- Le site applique une politique de sécurité du contenu (CSP) : il ne charge que ses propres fichiers et les polices Google, et il n'envoie de données nulle part.
- `SECURITY.md` explique comment signaler une faille en privé.
