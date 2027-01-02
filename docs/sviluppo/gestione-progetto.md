# Gestione del progetto su GitHub

Cosa c'è nel repository e cosa si imposta a mano. Stato al 11/12/2026.

## Nel repository (già configurato)

| Cosa | Dove |
|---|---|
| Issue form (segnalazione, richiesta) | `.github/ISSUE_TEMPLATE/` |
| Template di PR con i controlli di ROADMAP.md | `.github/pull_request_template.md` |
| Revisore predefinito | `.github/CODEOWNERS` |
| Note di release per categoria (label) | `.github/release.yml`, usato da `gh release create --generate-notes` |
| Aggiunta automatica al Project | `.github/workflows/progetto.yml` (inattivo finché non si imposta `PROJECT_NUMBER`) |
| Dependabot: Actions e `tests/requirements.txt` | `.github/dependabot.yml` |
| Label: `area:*`, `priorità:*`, `audit-finding`, `bloccata`, `da-proprietario`, `ci`, `dependencies` | impostate via `gh api` |
| Milestone `0.15.0` (ondata 3) e `0.16.0` (ondata 4) | impostati via `gh api`; le issue aperte della ROADMAP vi sono assegnate |

Il ruleset di `main` e `develop` (nessuna eliminazione né force-push, check `test` e `validate`) non è stato cambiato.

## Il Project v2 (da terminale con un token personale)

I Project v2 sono dell'utente, non del repository: servono lo scope `project` e un terminale con accesso al proprio account.

```bash
gh auth refresh -s project,read:project
gh project create --owner @me --title "wealth-management-it" --format json --jq .number
```

Con il numero restituito (qui `N`):

```bash
gh project link N --owner @me --repo eugeniorende/wealth-management-it
gh project field-create N --owner @me --name "Priorità" --data-type SINGLE_SELECT --single-select-options "Alta,Media,Bassa"
gh project field-create N --owner @me --name "Ondata" --data-type SINGLE_SELECT --single-select-options "0,1,2,3,4"
gh project field-create N --owner @me --name "Scadenza" --data-type DATE
```

Il campo `Status` esiste già (Todo, In Progress, Done). Per portare nel Project le issue e le PR aperte:

```bash
for u in $(gh issue list --repo eugeniorende/wealth-management-it --state open --json url --jq '.[].url'); do gh project item-add N --owner @me --url "$u"; done
```

Per attivare l'aggiunta automatica di quelle future:

```bash
gh variable set PROJECT_NUMBER --repo eugeniorende/wealth-management-it --body N
gh secret set PROJECT_TOKEN --repo eugeniorende/wealth-management-it
```

Dall'1/1/2027 il workflow usa `pull_request` al posto di `pull_request_target`, che GitHub blocca nei repository pubblici dal 2/12/2026: le PR da un fork non vengono aggiunte. Se il passo fallisce con `unknown owner type`, il token è scaduto o non ha lo scope `project`: va rigenerato e rimesso nel secret.

`PROJECT_TOKEN` è un token personale (classic con scope `project`, oppure fine-grained con accesso in lettura e scrittura ai Project dell'utente); il `GITHUB_TOKEN` del workflow non può scrivere su un Project dell'utente.

## Solo dall'interfaccia web

Né la CLI né l'API creano le viste (Board per `Status`, Table, Roadmap per `Scadenza`) né i workflow built-in del Project (ad esempio «issue chiusa → Done»): si impostano da *Project → Views* e *Project → Workflows*.
