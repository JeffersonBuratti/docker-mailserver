# Fork JeffersonBuratti / docker-mailserver

Upstream: [docker-mailserver/docker-mailserver](https://github.com/docker-mailserver/docker-mailserver) (MIT).

Este fork acrescenta **gestão da organização** em [`org-admin/`](org-admin/): painel web para contas, alias e identidade de envio, sem SQL, no formato de arquivo do provisioner FILE.

O motor de correio (Postfix, Dovecot, Rspamd) permanece o upstream. O painel não entra no container `mailserver`.
