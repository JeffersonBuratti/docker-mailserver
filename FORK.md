# Fork JeffersonBuratti / docker-mailserver

Upstream: [docker-mailserver/docker-mailserver](https://github.com/docker-mailserver/docker-mailserver) (MIT).

Este fork acrescenta **gestão da organização** em [`org-admin/`](org-admin/): contas, alias e identidade de envio, no formato de arquivo do provisioner FILE.

A conta administradora entra no **webmail**. O plugin Roundcube em `org-admin/roundcube-plugin/` coloca **Organização** no menu de Configurações (só papel `admin`). O painel não é um hostname público separado.

O motor de correio (Postfix, Dovecot, Rspamd) permanece o upstream.
