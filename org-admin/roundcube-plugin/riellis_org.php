<?php

/**
 * Menu Organização no Roundcube — só para conta com papel admin.
 */
class riellis_org extends rcube_plugin
{
    public $task = 'settings';
    public $noajax = true;
    public $noframe = true;

    function init()
    {
        $this->add_texts('localization/', ['organizacao']);
        $this->add_hook('settings_actions', [$this, 'settings_actions']);
        $this->register_action('plugin.riellis_org', [$this, 'page']);
    }

    function settings_actions($args)
    {
        if (!$this->is_admin()) {
            return $args;
        }
        $args['actions'][] = [
            'action' => 'plugin.riellis_org',
            'class'  => 'riellis-org',
            'label'  => 'organizacao',
            'domain' => 'riellis_org',
        ];
        return $args;
    }

    function page()
    {
        $rcmail = rcmail::get_instance();
        if (!$this->is_admin()) {
            $rcmail->output->show_message('error', 'error');
            return;
        }
        $this->include_stylesheet($this->local_skin_path() . '/riellis_org.css');
        $this->register_handler('plugin.body', [$this, 'body']);
        $rcmail->output->set_pagetitle($this->gettext('organizacao'));
        $rcmail->output->send('plugin');
    }

    function body()
    {
        $src = rcube::Q($this->sso_url());
        $title = rcube::Q($this->gettext('organizacao'));
        return html::div(
            ['class' => 'box riellis-org'],
            html::div(['class' => 'boxtitle'], $title)
            . html::tag('iframe', [
                'src' => $src,
                'class' => 'riellis-org-frame',
                'title' => $title,
            ], '')
        );
    }

    private function is_admin()
    {
        $user = strtolower((string) rcmail::get_instance()->get_user_name());
        $path = '/var/roundcube/organization.json';
        if (!is_readable($path)) {
            return false;
        }
        $raw = file_get_contents($path);
        if ($raw === false) {
            return false;
        }
        $org = json_decode($raw, true);
        if (!is_array($org) || !isset($org['people']) || !is_array($org['people'])) {
            return false;
        }
        $person = $org['people'][$user] ?? null;
        return is_array($person) && (($person['role'] ?? '') === 'admin');
    }

    private function sso_url()
    {
        $secret = getenv('ORG_ADMIN_SECRET');
        $user = strtolower((string) rcmail::get_instance()->get_user_name());
        if ($secret === false || $secret === '') {
            return '/organizacao/';
        }
        $exp = time() + 300;
        $sig = hash_hmac('sha256', $user . ':' . $exp, $secret);
        return '/organizacao/sso?u=' . rawurlencode($user)
            . '&e=' . $exp
            . '&s=' . $sig;
    }
}
