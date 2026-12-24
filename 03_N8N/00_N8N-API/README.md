# N8N API

## Prerequisite

Get N8N API KEY - `http://localhost:5678/settings/api`

Save it into `.env` file
ex.

```
N8N_API_KEY=abcd1234
```

## Swagger

`http://localhost:5678/api/v1/docs/`

The full OpenAPI specification is checked in as [`openapi.yml`](./openapi.yml). It
is the self-contained spec bundled with the running n8n version, so it always
reflects every endpoint your instance actually exposes (workflows, credentials,
executions, data tables, folders, projects, insights, and more).

## Run the scripts

### Enhanced Script (workflow_manager.py) - Recommended

#### Backup Operations

**Backup all workflows**:

```bash
uv run workflow_manager.py backup ./n8n_backup
```

#### Workflow Management

**Delete all workflows**:

```bash
uv run workflow_manager.py delete
```

**Import workflows from folder**:

```bash
uv run workflow_manager.py import ../02_Basics/01-flow
```

## Creating Credentials from a Config File

The example workflows need credentials (OpenAI, Anthropic, Slack, the local
databases, etc.). Instead of clicking through the n8n UI for each one, you can
fill your API keys into a config file once and let the script create them all
through the n8n API.

### 1. Copy the template and fill in your keys

```bash
cp credentials.config.example.yml credentials.config.yml
```

Open `credentials.config.yml` and replace `CHANGE_ME` for the providers you
want. The template already lists every credential the course workflows use.
The local database stack ([`../databases`](../databases/README.md), or the full
`Version_3/03_DB/2_ecommerce`) is fully pre-filled with its local defaults
(`host.docker.internal` + host ports), so those credentials are created without
any edit.

```yaml
credentials:
  - name: OpenAI account
    type: openAiApi
    data:
      apiKey: sk-...your-real-key... # was CHANGE_ME

  - name: Anthropic account
    type: anthropicApi
    data:
      apiKey: CHANGE_ME # left as-is -> this credential is skipped
```

`credentials.config.yml` is git-ignored, so your real keys are never committed.

### 2. Create the credentials

```bash
# Preview which credentials would be created (nothing is written)
uv run workflow_manager.py credentials credentials.config.yml --dry-run

# Actually create them
uv run workflow_manager.py credentials credentials.config.yml
```

**"If filled" behavior:** a credential is created only when it is fully filled
in. Any credential still containing an empty value or the `CHANGE_ME`
placeholder is skipped, so you only ever provision the providers you configured.
Credentials that need no secret (local Ollama and the local ecommerce
databases) are created as-is — delete their blocks from the config if you don't
want them.

The command creates a new credential on every run; it does not check for an
existing one with the same name. Run it once per n8n instance.

The script prints the new credential ID for each one it creates, for example:

```
✓ Created: OpenAI account (openAiApi) -> id o2dfDk5MP1rvhOJC
⏭  Skipped (not filled in): Anthropic account (anthropicApi)
```

> **Note — linking credentials to workflows:** the n8n API assigns a **new ID**
> to every credential it creates, so the credential IDs saved in the workflow
> files never exist in your n8n. The `import` command fixes this: it links every
> node to the credential with the same type and name (or to the only credential
> of that type). So **create the credentials first, then import the workflows.**
> A node that finds no match keeps its old ID, and the import prints a `⚠` line
> for it — select the credential on that node in the n8n UI.

> **Note — OAuth2 credentials (Gmail, Google Sheets):** these cannot be fully
> created from a config file. You can pre-create the client id/secret, but the
> OAuth token is only produced by clicking **"Connect my account"** in the n8n
> UI to run the Google consent flow. They are commented out in the template for
> this reason.

## Backup and Restore Process

### Creating a Workflow Backup

**Backup all workflows**:

```bash
uv run workflow_manager.py backup ./my_n8n_backup_$(date +%Y%m%d)
```

This creates:

- `./my_n8n_backup_YYYYMMDD/` - All workflow JSON files
- `./my_n8n_backup_YYYYMMDD/backup_summary.json` - Backup summary

### Restoring to a New N8N Instance

**Restore workflows**:

```bash
uv run workflow_manager.py import ./my_n8n_backup_YYYYMMDD
```

### Complete Replacement (Delete + Import)

To completely replace all workflows with a backup:

```bash
# Step 1: Delete all existing workflows
uv run workflow_manager.py delete

# Step 2: Import workflows from backup
uv run workflow_manager.py import ./my_n8n_backup_YYYYMMDD
```

⚠️ **Important**: The N8N API does not provide credential **export** (secrets
are never returned), so credentials are not part of a workflow backup. To
recreate them on a new instance, fill in your keys once and run
`uv run workflow_manager.py credentials credentials.config.yml` (see
[Creating Credentials from a Config File](#creating-credentials-from-a-config-file)).
