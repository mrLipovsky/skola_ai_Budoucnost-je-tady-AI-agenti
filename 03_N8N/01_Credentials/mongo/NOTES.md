# Prerequisite

> n8n runs in a container, so `localhost` / `127.0.0.1` is the n8n container itself.
> Use `host.docker.internal` + the HOST port of the database. Do not use the IP address of your computer.

# Notes

Configuration Type: `Connection String`

Connection string
`mongodb://admin:admin123@host.docker.internal:27017/?authSource=admin`

Database
`ecommerce`

The user `admin` lives in the `admin` database, so the string needs
`?authSource=admin`. The "Values" configuration type cannot set it, and the login
fails.

MongoDB credentials: https://docs.n8n.io/integrations/builtin/credentials/mongodb/
