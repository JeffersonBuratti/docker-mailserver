const app = document.getElementById("app");

function el(html) {
  const wrap = document.createElement("div");
  wrap.innerHTML = html.trim();
  return wrap.firstElementChild;
}

function esc(value) {
  return String(value)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}

async function api(path, options = {}) {
  const url = path.startsWith("api/") ? path : path.replace(/^\/api\//, "api/");
  const response = await fetch(url, {
    credentials: "same-origin",
    headers: { "Content-Type": "application/json", ...(options.headers || {}) },
    ...options,
  });
  const data = await response.json();
  if (!response.ok) {
    throw new Error(data.error || "falhou");
  }
  return data;
}

function field(label, name, attrs = "") {
  return `<label>${label}<input name="${name}" ${attrs} /></label>`;
}

function renderLogin(error = "") {
  app.replaceChildren(
    el(`
    <section class="login plate">
      <h1>Quadro da organização</h1>
      <p>Gestão de caixas, alias e identidade de envio. Mesmos arquivos do docker-mailserver.</p>
      <form class="grid" id="login">
        <label>Senha do painel<input name="password" type="password" autocomplete="current-password" required /></label>
        <button type="submit">Entrar</button>
        <p class="err">${esc(error)}</p>
      </form>
    </section>
  `)
  );
  app.querySelector("#login").addEventListener("submit", async (event) => {
    event.preventDefault();
    const password = new FormData(event.target).get("password");
    try {
      await api("/api/login", { method: "POST", body: JSON.stringify({ password }) });
      await loadDesk();
    } catch (err) {
      renderLogin(err.message);
    }
  });
}

function personCard(person) {
  const aliases = person.aliases.map((item) => `<span class="tag">${esc(item)}</span>`).join("") || "sem alias";
  return `
    <article class="slot" data-email="${esc(person.email)}">
      <div>
        <b>${esc(person.display_name || person.email)}</b>
        <div class="meta">${esc(person.email)} · ${person.role === "admin" ? "administração" : "membro"}</div>
        <div class="meta">${aliases}</div>
      </div>
      <div class="row">
        <button class="ghost" data-edit>Identidade</button>
        <button class="danger" data-del>Apagar</button>
      </div>
    </article>
  `;
}

function renderDesk(state, error = "") {
  const org = state.organization;
  const domains = org.domains.map((d) => `<span class="tag">${esc(d)}</span>`).join("") || "nenhum domínio ainda";
  app.replaceChildren(
    el(`
    <main>
      <header class="mast">
        <div>
          <h1>${esc(org.name || "Sem nome")}</h1>
          <p>Caixas reais à esquerda. Alias é apelido, não login. Identidade é o nome no From.</p>
          <div>${domains}</div>
        </div>
        ${window.self === window.top ? '<button class="ghost" id="logout">Sair</button>' : ""}
      </header>
      <p class="err">${esc(error)}</p>
      <section class="grid two">
        <form class="plate grid" id="org-name">
          <h2>Organização</h2>
          ${field("Nome", "name", `value="${esc(org.name || "")}" required`)}
          <button type="submit">Gravar nome</button>
        </form>
        <form class="plate grid" id="org-domain">
          <h2>Domínio</h2>
          ${field("Domínio de correio", "domain", 'placeholder="riellistecnologia.com.br" required')}
          <button type="submit">Incluir domínio</button>
        </form>
      </section>
      <section class="plate" style="margin-top:1rem">
        <h2>Pessoas / caixas</h2>
        <div class="slots">${state.people.map(personCard).join("") || "<p class='meta'>Nenhuma caixa ainda.</p>"}</div>
        <form class="grid two" id="add-box" style="margin-top:1rem">
          ${field("Nome no From", "display_name", "required")}
          ${field("E-mail da caixa", "email", 'placeholder="jefferson@dominio.com.br" required')}
          ${field("Senha", "password", 'type="password" required')}
          <label>Papel
            <select name="role">
              <option value="admin">administração</option>
              <option value="member" selected>membro</option>
            </select>
          </label>
          <button type="submit">Criar caixa</button>
        </form>
      </section>
      <section class="plate" style="margin-top:1rem">
        <h2>Alias</h2>
        <div class="slots">
          ${
            state.aliases
              .map(
                (item) => `
            <article class="slot">
              <div>
                <b>${esc(item.address)}</b>
                <div class="meta">entrega em ${esc(item.destinations.join(", "))}</div>
              </div>
              <button class="danger" data-alias="${esc(item.address)}">Apagar</button>
            </article>
          `
              )
              .join("") || "<p class='meta'>Nenhum alias.</p>"
          }
        </div>
        <form class="grid two" id="add-alias" style="margin-top:1rem">
          ${field("Alias", "address", 'placeholder="admin@dominio.com.br" required')}
          ${field("Cai na caixa", "destination", 'placeholder="jefferson@dominio.com.br" required')}
          <button type="submit">Criar alias</button>
        </form>
      </section>
    </main>
  `)
  );

  const logout = app.querySelector("#logout");
  if (logout) {
    logout.addEventListener("click", async () => {
      await api("/api/logout", { method: "POST", body: "{}" });
      renderLogin();
    });
  }
  bindForm("#org-name", "/api/organization", (fd) => ({ name: fd.get("name") }));
  bindForm("#org-domain", "/api/domains", (fd) => ({ domain: fd.get("domain") }));
  bindForm("#add-box", "/api/mailboxes", (fd) => ({
    display_name: fd.get("display_name"),
    email: fd.get("email"),
    password: fd.get("password"),
    role: fd.get("role"),
    organization_label: org.name,
  }));
  bindForm("#add-alias", "/api/aliases", (fd) => ({
    address: fd.get("address"),
    destination: fd.get("destination"),
  }));

  app.querySelectorAll("[data-del]").forEach((button) => {
    button.addEventListener("click", async () => {
      const email = button.closest("[data-email]").dataset.email;
      try {
        const next = await api(`/api/mailboxes/${encodeURIComponent(email)}`, { method: "DELETE" });
        renderDesk(next);
      } catch (err) {
        renderDesk(state, err.message);
      }
    });
  });
  app.querySelectorAll("[data-alias]").forEach((button) => {
    button.addEventListener("click", async () => {
      try {
        const next = await api(`/api/aliases/${encodeURIComponent(button.dataset.alias)}`, { method: "DELETE" });
        renderDesk(next);
      } catch (err) {
        renderDesk(state, err.message);
      }
    });
  });
  app.querySelectorAll("[data-edit]").forEach((button) => {
    button.addEventListener("click", async () => {
      const card = button.closest("[data-email]");
      const email = card.dataset.email;
      const person = state.people.find((item) => item.email === email);
      const display = window.prompt("Nome no From", person.display_name || "");
      if (display === null) return;
      try {
        const next = await api(`/api/mailboxes/${encodeURIComponent(email)}`, {
          method: "PATCH",
          body: JSON.stringify({ display_name: display, organization_label: org.name, role: person.role }),
        });
        renderDesk(next);
      } catch (err) {
        renderDesk(state, err.message);
      }
    });
  });
}

function bindForm(selector, path, body) {
  const form = app.querySelector(selector);
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    try {
      const next = await api(path, {
        method: "POST",
        body: JSON.stringify(body(new FormData(form))),
      });
      renderDesk(next);
    } catch (err) {
      const current = await api("/api/organization");
      renderDesk(current, err.message);
    }
  });
}

async function loadDesk() {
  const session = await api("/api/session");
  if (!session.ok) {
    renderLogin();
    return;
  }
  renderDesk(await api("/api/organization"));
}

loadDesk().catch(() => renderLogin());
