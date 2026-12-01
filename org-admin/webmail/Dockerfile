FROM roundcube/roundcubemail:1.6.11-apache
RUN a2enmod proxy proxy_http headers
COPY organizacao.conf /etc/apache2/conf-enabled/organizacao.conf
