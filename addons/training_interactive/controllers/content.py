import html
import json
import mimetypes
from pathlib import Path
from odoo import http
from odoo.http import request
from odoo.exceptions import AccessError, ValidationError
from werkzeug.exceptions import Forbidden, NotFound
from ..services.archive import safe_path


def origin():
    return request.httprequest.scheme + "://" + request.httprequest.host


def headers(mime, portal=None, content=None):
    values = [
        ("Content-Type", mime),
        ("Cache-Control", "no-store"),
        ("X-Content-Type-Options", "nosniff"),
        ("Referrer-Policy", "no-referrer"),
        ("Permissions-Policy", "camera=(), microphone=(), geolocation=()"),
    ]
    if portal:
        values.append(
            (
                "Content-Security-Policy",
                "default-src 'none'; script-src 'self' 'unsafe-inline' 'unsafe-eval'; "
                "style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; font-src 'self' data:; media-src 'none'; "
                "connect-src 'self'; frame-src 'self'; object-src 'none'; base-uri 'none'; form-action 'none'; "
                # #95: allow-forms lets a package handle its own form; form-action 'none' still
                # forbids any form from being sent anywhere.
                "frame-ancestors %s %s; sandbox allow-scripts allow-same-origin allow-forms" % (portal, content),
            )
        )
    return values


class Content(http.Controller):
    @http.route("/training/interactive/preview/<int:version_id>", auth="user", type="http", methods=["GET"])
    def preview(self, version_id, **kw):
        service = request.env["training.elearning.lease"]
        portal, content = service._origins()
        if origin() != portal:
            raise Forbidden()
        version = request.env["training.elearning.version"].browse(version_id).exists()
        if not version:
            raise NotFound()
        lease, token = service._issue(version)
        return self._parent(version, lease, token, portal, content)

    @http.route("/training/interactive/preview/<int:version_id>/renew", auth="user", type="http", methods=["POST"])
    def preview_renew(self, version_id, **values):
        if origin() != request.env["training.elearning.lease"]._origins()[0]:
            raise Forbidden()
        try:
            lease = request.env["training.elearning.lease"].sudo().browse(int(values.get("lease", "0"))).exists()
        except ValueError:
            raise Forbidden() from None
        if (
            not lease
            or lease.user_id != request.env.user
            or not lease._is_preview()
            or lease.version_id.id != version_id
        ):
            raise Forbidden()
        lease._renew()
        return request.make_json_response({"ok": True}, headers=[("Cache-Control", "no-store")])

    def _parent(self, version, lease, token, portal, content, attempt=None):
        context = lease._player_context()
        config = {"origin": content, "nonce": lease.nonce, "csrf": request.csrf_token(), "lease": lease.id, **context}
        source = content + "/tm-content/" + token + "/launch"
        number = attempt.sudo().number if attempt else None
        # One bar above the content: leave, what is open, which attempt, whether it is saved and what follows.
        page = (
            '<!doctype html><html lang="fr"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
            "<title>%s</title><style>"
            "body{margin:0;font-family:system-ui,'Segoe UI',Arial,sans-serif;color:#2f3947;background:#f4f6f9}"
            "header{display:flex;flex-wrap:wrap;gap:.5rem 1.5rem;align-items:center;padding:.75rem 1.25rem;background:#0b2545;color:#fff}"
            "header a{color:#fff;font-weight:700;text-decoration:none;white-space:nowrap}header a:hover,header a:focus{text-decoration:underline}"
            "h1{flex:1 1 16rem;margin:0;font-size:1.1rem}header span{font-size:.9rem;white-space:nowrap}#status{color:#d9f2e3}"
            "#next{white-space:normal;text-align:left}#next small{display:block;font-weight:400}"
            "#next:disabled{border-color:#8fa3bd;color:#c6d4e6;cursor:not-allowed}#next.ready{background:#ffc20e;border-color:#ffc20e;color:#081b33}"
            "button{font:inherit;font-weight:700;padding:.3rem .8rem;border:2px solid #fff;background:none;color:#fff;cursor:pointer}"
            "main{padding:1rem 1.25rem}iframe{display:block;width:100%%;height:calc(100vh - 9rem);min-height:24rem;border:1px solid #d5deea;background:#fff}"
            "p{margin:.75rem 0 0;font-size:.9rem}</style><header>" % html.escape(version.resource_id.name)
        )
        if context["back"]:
            page += '<a href="%s">← Quitter le module</a>' % html.escape(context["back"], quote=True)
        page += "<h1>%s</h1>" % html.escape(version.resource_id.name)
        if number:
            page += "<span>Tentative %s</span>" % number
        page += '<span id="status" role="status">Chargement…</span>'
        following = context.get("next")
        if following:
            # The next activity opens from here: discreet during the work, highlighted once it is done.
            # While it is locked, the link is disabled and says why.
            opened = following["open"]
            page += '<button id="next" type="button"%s%s>Suivant : %s →%s</button>' % (
                ' class="ready"' if opened and context.get("completed") else "",
                "" if opened else " disabled",
                html.escape(following["label"]),
                "" if opened else "<small>Terminez cette activité pour ouvrir la suite</small>",
            )
        remark = context.get("remark")
        if remark:
            # Supplied by the learner context: the remark goes to the author without leaving the content.
            page += '<button id="remark" type="button" data-remark-url="%s" data-remark-page="%s" data-remark-csrf="%s">Une remarque ?</button>' % (
                html.escape(remark["url"], quote=True),
                html.escape(remark["page"], quote=True),
                html.escape(config["csrf"], quote=True),
            )
        page += "</header><main>"
        page += (
            '<iframe id="content" title="Contenu interactif" sandbox="allow-scripts allow-same-origin allow-forms" referrerpolicy="no-referrer" src="%s"></iframe>'
            % html.escape(source, quote=True)
        )
        if context["save"]:
            page += (
                "<p>Vos réponses sont enregistrées au fur et à mesure : vous pouvez quitter et reprendre plus tard. "
                "Activité formative : elle ne délivre pas d’attestation.</p>"
            )
        else:
            page += "<p>Aperçu : rien n’est enregistré.</p>"
        page += "</main>"
        page += (
            '<script id="config" type="application/json">%s</script><script src="/training_interactive/static/src/parent.js"></script>%s</html>'
            % (
                json.dumps(config).replace("<", "\\u003c"),
                '<script src="/training_interactive/static/src/remark.js"></script>' if remark else "",
            )
        )
        return request.make_response(
            page,
            headers=headers("text/html; charset=utf-8")
            + [
                (
                    "Content-Security-Policy",
                    "default-src 'none'; script-src 'self'; style-src 'unsafe-inline'; frame-src %s; connect-src 'self'; base-uri 'none'; frame-ancestors 'self'"
                    % content,
                )
            ],
        )

    def _lease(self, token):
        service = request.env["training.elearning.lease"]
        portal, content = service._origins()
        if origin() != content:
            raise Forbidden()
        try:
            return service._resolve(token), portal, content
        except (AccessError, ValidationError):
            raise Forbidden() from None

    @http.route(
        "/tm-content/<string:token>/file/<path:filename>",
        auth="public",
        type="http",
        methods=["GET"],
        save_session=False,
    )
    def file(self, token, filename, **kw):
        lease, portal, content = self._lease(token)
        try:
            safe_path(filename)
        except ValueError:
            raise NotFound() from None
        record = (
            request.env["training.elearning.file"]
            .sudo()
            .search([("version_id", "=", lease.version_id.id), ("path", "=", filename)], limit=1)
        )
        if not record:
            raise NotFound()
        mime = mimetypes.guess_type(filename)[0] or "application/octet-stream"
        return request.make_response(record.data.content, headers=headers(mime, portal, content))

    @http.route("/tm-content/<string:token>/launch", auth="public", type="http", methods=["GET"], save_session=False)
    def launch(self, token, **kw):
        lease, portal, content = self._lease(token)
        version = lease.version_id
        snapshot = lease._content_snapshot()
        config = {
            "kind": version.resource_id.format,
            "version": version.id,
            "entrypoint": version.entrypoint,
            "state": snapshot["state"],
            # Read-only states of the same learner in the other contents of the course.
            "course": snapshot.get("course", []),
            "nonce": lease.nonce,
            "portal": portal,
        }
        root = "/tm-content/" + token
        page = (
            '<!doctype html><html lang="fr"><meta charset="utf-8"><title>Lecteur isolé</title><div id="player"></div>'
        )
        page += '<script id="config" type="application/json">%s</script>' % json.dumps(config).replace("<", "\\u003c")
        vendor = "h5p/main.bundle.js" if config["kind"] == "h5p" else "scorm12.min.js"
        page += '<script src="%s/vendor/%s"></script><script src="%s/runner.js"></script></html>' % (root, vendor, root)
        return request.make_response(page, headers=headers("text/html; charset=utf-8", portal, content))

    @http.route(
        "/tm-content/<string:token>/vendor/<path:filename>",
        auth="public",
        type="http",
        methods=["GET"],
        save_session=False,
    )
    def vendor(self, token, filename, **kw):
        lease, portal, content = self._lease(token)
        try:
            safe_path(filename)
        except ValueError:
            raise NotFound() from None
        root = Path(__file__).resolve().parents[1] / "vendor"
        path = (root / filename).resolve()
        if (
            root not in path.parents
            or not path.is_file()
            or path.suffix not in (".js", ".css", ".woff", ".woff2", ".ttf", ".svg", ".png", ".gif")
        ):
            raise NotFound()
        return request.make_response(
            path.read_bytes(),
            headers=headers(mimetypes.guess_type(filename)[0] or "application/octet-stream", portal, content),
        )

    @http.route("/tm-content/<string:token>/runner.js", auth="public", type="http", methods=["GET"], save_session=False)
    def runner(self, token, **kw):
        lease, portal, content = self._lease(token)
        data = (Path(__file__).resolve().parents[1] / "static/src/runner.js").read_bytes()
        return request.make_response(data, headers=headers("application/javascript", portal, content))
