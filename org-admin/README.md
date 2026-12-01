# org-admin

Painel da organização para este fork do [docker-mailserver](https://github.com/docker-mailserver/docker-mailserver).

O DMS não tem UI. Este serviço escreve os **mesmos arquivos** que o `setup email` / `setup alias`:

| Arquivo | Uso |
| --- | --- |
| `postfix-accounts.cf` | caixas (login) |
| `postfix-virtual.cf` | alias |
| `organization.json` | nome da org, papéis, identidade de envio |

Alias não é login. Identidade é o nome no From — o Roundcube continua sendo o webmail.

## Local

```bash
export ORG_ADMIN_PASSWORD='uma-senha-forte'
python3 app.py
```

Abre `http://127.0.0.1:1870`. O diretório de config padrão é `org-admin/var/config`.

Para apontar para o volume do mailserver:

```bash
export DMS_CONFIG=/caminho/docker-data/dms/config
export ORG_ADMIN_PASSWORD='...'
python3 app.py
```

O change-detection do DMS recarrega sozinho quando esses arquivos mudam.

## Testes

```bash
python3 -m unittest discover -s tests -v
```
