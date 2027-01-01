// Les vingt mini-jeux, partagés par « Qui peut faire mieux ? » (defi.html) et le défi du jour (jour.html).
// La page doit contenir #scene (canvas), #consigne et #commandes. Chaque jeu dessine sur une scène de 400 × 360, puis appelle fin(erreur, tolérance, phrase).
// Note : 100 × exp(-0,5 × (erreur / tolérance)²). Une erreur égale à la tolérance donne environ 61 points.
"use strict";
const $ = id => document.getElementById(id);
const L = 400, H = 360, NOIR = "#121212", VERT = "#15803d", ROUGE = "#dc2626";
const calme = matchMedia("(prefers-reduced-motion: reduce)").matches;
let alea = Math.random;  // le défi du jour le remplace par un tirage identique pour tout le monde
const hasard = (a, b) => a + alea() * (b - a);
const entier = (a, b) => Math.floor(hasard(a, b + 1));
const borner = (v, a, b) => Math.max(a, Math.min(b, v));
const note = (erreur, tolerance) => Math.round(100 * Math.exp(-0.5 * (erreur / tolerance) ** 2));
// Pour les jeux comptés en points : l'erreur qui, avec une tolérance de 1, donne cette note
const enPoints = p => Math.sqrt(-2 * Math.log(borner(p, 0, 100) / 100));
const virgule = (v, d = 1) => v.toFixed(d).replace(".", ",");

function el(tag, attrs = {}, ...enfants) {
    const e = document.createElement(tag);
    for (const [k, v] of Object.entries(attrs)) k.startsWith("on") ? e.addEventListener(k.slice(2), v) : e.setAttribute(k, v);
    e.append(...enfants);
    return e;
}

// ---------- Scène ----------
const scene = $("scene"), ctx = scene.getContext("2d");
const densite = Math.min(3, Math.max(2, window.devicePixelRatio || 1));
scene.width = L * densite; scene.height = H * densite;
ctx.scale(densite, densite);
ctx.lineCap = ctx.lineJoin = "round";
const effacer = () => ctx.clearRect(0, 0, L, H);
function disque(x, y, r, couleur) { ctx.fillStyle = couleur; ctx.beginPath(); ctx.arc(x, y, r, 0, 7); ctx.fill(); }
function trait(points, couleur, largeur = 4, tirets = []) {
    ctx.strokeStyle = couleur; ctx.lineWidth = largeur; ctx.setLineDash(tirets);
    ctx.beginPath(); points.forEach(([x, y], i) => i ? ctx.lineTo(x, y) : ctx.moveTo(x, y)); ctx.stroke(); ctx.setLineDash([]);
}
function texte(t, x, y, taille = 22, couleur = NOIR) {
    ctx.fillStyle = couleur; ctx.font = `800 ${taille}px "Trebuchet MS", system-ui, sans-serif`; ctx.textAlign = "center"; ctx.fillText(t, x, y);
}
function position(ev) { const r = scene.getBoundingClientRect(); return [(ev.clientX - r.left) * L / r.width, (ev.clientY - r.top) * H / r.height]; }

// ---------- Son ----------
let audio = null;
function reveillerSon() { try { audio = audio || new (window.AudioContext || window.webkitAudioContext)(); audio.resume(); } catch (e) { audio = null; } }
function bip(f, quand = 0, duree = 0.09, volume = 0.3) {
    if (!audio) return;
    const t = audio.currentTime + quand, o = audio.createOscillator(), g = audio.createGain();
    o.type = "triangle"; o.frequency.value = f;
    g.gain.setValueAtTime(volume, t); g.gain.exponentialRampToValueAtTime(0.0001, t + duree);
    o.connect(g).connect(audio.destination); o.start(t); o.stop(t + duree);
}

// ---------- Manche en cours : tout ce qu'un jeu lance est arrêté quand on le quitte ----------
let manche = null;
function nouvelleManche() {
    if (manche) manche.arret.abort();
    const arret = new AbortController(), minuteurs = [];
    arret.signal.addEventListener("abort", () => minuteurs.forEach(clearTimeout));
    manche = {
        arret, solution: null, finie: false,
        ecouter: (type, f, cible = scene) => cible.addEventListener(type, f, {signal: arret.signal}),
        plusTard: (f, ms) => minuteurs.push(setTimeout(f, ms)),
        // Appelle f(secondes écoulées) à chaque image, jusqu'à ce qu'elle renvoie false
        animer: f => {
            const debut = performance.now();
            const image = () => { if (!arret.signal.aborted && f((performance.now() - debut) / 1000) !== false) requestAnimationFrame(image); };
            requestAnimationFrame(image);
        },
    };
    return manche;
}
const dire = t => { $("consigne").textContent = t; };
const commandes = (...e) => $("commandes").replaceChildren(...e);

// Tirer un point sur la scène : bouge(p) pendant le geste, lache(p) à la fin
function glisser(m, bouge, lache) {
    let actif = false;
    m.ecouter("pointerdown", ev => { if (m.finie) return; actif = true; try { scene.setPointerCapture(ev.pointerId); } catch (e) { /* pointeur déjà relâché */ } bouge(position(ev), true); });
    m.ecouter("pointermove", ev => { if (actif && !m.finie) bouge(position(ev), false); });
    m.ecouter("pointerup", ev => { if (actif && !m.finie) { actif = false; lache(position(ev)); } });
    m.ecouter("pointercancel", () => { actif = false; });
}

// ---------- Formes ----------
function patate() {  // forme fermée irrégulière, mais jamais croisée
    const n = 9, rayons = Array.from({length: n}, () => hasard(65, 150)), tour = hasard(0, 6);
    return rayons.map((r, i) => [L / 2 + r * Math.cos(tour + i * 2 * Math.PI / n), H / 2 + r * Math.sin(tour + i * 2 * Math.PI / n)]);
}
function remplir(pts, couleur) { ctx.fillStyle = couleur; ctx.beginPath(); pts.forEach(([x, y], i) => i ? ctx.lineTo(x, y) : ctx.moveTo(x, y)); ctx.closePath(); ctx.fill(); }
function aireEtCentre(pts) {
    let a = 0, cx = 0, cy = 0;
    pts.forEach(([x1, y1], i) => { const [x2, y2] = pts[(i + 1) % pts.length], c = x1 * y2 - x2 * y1; a += c; cx += (x1 + x2) * c; cy += (y1 + y2) * c; });
    return {aire: Math.abs(a / 2), centre: a ? [cx / (3 * a), cy / (3 * a)] : [0, 0]};
}
function cote(pts, [ax, ay], [bx, by]) {  // partie de la forme d'un seul côté de la droite AB
    const d = ([x, y]) => (bx - ax) * (y - ay) - (by - ay) * (x - ax), res = [];
    pts.forEach((p, i) => {
        const q = pts[(i + 1) % pts.length], dp = d(p), dq = d(q);
        if (dp >= 0) res.push(p);
        if (dp * dq < 0) { const k = dp / (dp - dq); res.push([p[0] + (q[0] - p[0]) * k, p[1] + (q[1] - p[1]) * k]); }
    });
    return res;
}

// ---------- Couleurs ----------
function hslVersLab(h, s, l) {
    s /= 100; l /= 100;
    const f = n => { const k = (n + h / 30) % 12; return l - s * Math.min(l, 1 - l) * Math.max(-1, Math.min(k - 3, 9 - k, 1)); };
    const [r, g, b] = [f(0), f(8), f(4)].map(c => c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4);
    const g3 = t => t > 0.008856 ? Math.cbrt(t) : 7.787 * t + 16 / 116;
    const x = g3((0.4124 * r + 0.3576 * g + 0.1805 * b) / 0.95047), y = g3(0.2126 * r + 0.7152 * g + 0.0722 * b), z = g3((0.0193 * r + 0.1192 * g + 0.9505 * b) / 1.08883);
    return [116 * y - 16, 500 * (x - y), 200 * (y - z)];
}

// ---------- Les jeux ----------
const JEUX = {
    compte: {
        pret: true, nom: "Compte", famille: "classiques", couleur: "#fb923c", resume: "Combien de points ?",
        icone: '<g fill="#121212"><circle cx="20" cy="26" r="7"/><circle cx="44" cy="16" r="7"/><circle cx="72" cy="28" r="7"/><circle cx="32" cy="52" r="7"/><circle cx="60" cy="54" r="7"/><circle cx="84" cy="60" r="7"/><circle cx="18" cy="80" r="7"/><circle cx="48" cy="82" r="7"/><circle cx="74" cy="86" r="7"/></g>',
        aide: corse => corse ? "Des points vont bouger dans tous les sens pendant 2 secondes. Estime combien il y en a." : "Des points s'affichent pendant 2 secondes. Estime combien il y en a.",
        jouer(m, corse, fin) {
            const total = m.solution = entier(45, 85), points = [];
            while (points.length < total) {
                const p = {x: hasard(14, L - 14), y: hasard(14, H - 14), vx: hasard(-90, 90), vy: hasard(-90, 90)};
                if (points.every(q => Math.hypot(p.x - q.x, p.y - q.y) > 19)) points.push(p);
            }
            // Position au bout de t secondes, en rebondissant sur les bords
            const rebond = (v, a, b) => { const l = b - a, u = (((v - a) % (2 * l)) + 2 * l) % (2 * l); return a + (u > l ? 2 * l - u : u); };
            const dessiner = t => { effacer(); points.forEach(p => disque(rebond(p.x + p.vx * t, 10, L - 10), rebond(p.y + p.vy * t, 10, H - 10), 7, NOIR)); };
            m.animer(t => {
                if (t < 2) { dessiner(corse ? t : 0); return true; }
                effacer(); texte("Alors, combien ?", L / 2, H / 2, 30);
                const champ = el("input", {type: "number", inputmode: "numeric", min: 1, max: 300, id: "reponse-compte", "aria-label": "Nombre de points"});
                const valider = () => {
                    const v = Number(champ.value);
                    if (!champ.value || v < 0 || m.finie) return;
                    dessiner(corse ? 2 : 0);
                    fin(Math.abs(v - total) / total, corse ? 0.32 : 0.2, `Il y en avait ${total}. Tu as dit ${v}.`);
                };
                champ.addEventListener("keydown", ev => { if (ev.key === "Enter") valider(); });
                commandes(el("div", {class: "nombre"}, champ, el("button", {type: "button", class: "noir", onclick: valider}, "Valider")));
                champ.focus({preventScroll: true});
                return false;
            });
        },
    },

    trajectoire: {
        pret: true, nom: "Trajectoire", famille: "classiques", couleur: "#4ade80", resume: "Où tombe la balle ?",
        icone: '<path d="M10 82Q38 -14 66 44" fill="none" stroke="#121212" stroke-width="5" stroke-dasharray="1 11" stroke-linecap="round"/><circle cx="67" cy="47" r="9" fill="#121212"/><path d="M6 92H94" stroke="#121212" stroke-width="6"/>',
        aide: corse => corse ? "La balle disparaît en plein vol, puis rebondit sur le mur. Touche l'endroit où elle touche le sol." : "La balle disparaît en plein vol. Touche l'endroit où elle touche le sol.",
        jouer(m, corse, fin) {
            const sol = 320, duree = hasard(1.5, 2), sommet = hasard(190, 270), depart = 24;
            // Distance parcourue sans mur ; avec un mur, la balle repart dans l'autre sens
            const portee = corse ? hasard(430, 600) : hasard(210, 350), inverse = alea() < 0.5, mur = L - 12;
            const pos = t => {
                const k = t / duree; let x = depart + portee * k;
                if (corse && x > mur) x = 2 * mur - x;
                return [inverse ? L - x : x, sol - 4 * sommet * k * (1 - k)];
            };
            const arrivee = m.solution = pos(duree)[0], cache = duree * (corse ? 0.5 : 0.55);
            const decor = () => { effacer(); trait([[0, sol + 9], [L, sol + 9]], NOIR, 5); if (corse) { const x = inverse ? 6 : L - 6; trait([[x, 20], [x, sol + 9]], NOIR, 8); } };
            const arc = (a, b, couleur) => trait(Array.from({length: 50}, (_, i) => pos(a + (b - a) * i / 49)), couleur, 3, [2, 8]);
            decor(); disque(...pos(0), 9, NOIR);
            m.plusTard(() => m.animer(t => {
                decor(); arc(0, Math.min(t, cache), "#9ca3af");
                if (t < cache) { disque(...pos(t), 9, NOIR); return true; }
                dire("À toi : touche le point de chute.");
                m.ecouter("pointerdown", ev => {
                    if (m.finie) return;
                    const x = borner(position(ev)[0], 0, L), ecart = Math.abs(x - arrivee);
                    m.finie = true;
                    m.animer(t2 => {
                        const t3 = Math.min(duree, cache + (calme ? 9 : t2));
                        decor(); arc(0, t3, VERT); disque(x, sol, 7, ROUGE); disque(...pos(t3), 9, VERT);
                        if (t3 < duree) return true;
                        trait([[x, sol + 24], [arrivee, sol + 24]], ROUGE, 4);
                        fin(ecart, corse ? 48 : 32, ecart < 4 ? "Pile dessus !" : `Tu es à ${virgule(ecart / L * 100)} % de l'écran du point de chute.`);
                        return false;
                    });
                });
                return false;
            }), 700);
        },
    },

    angle: {
        nom: "Angle", famille: "classiques", couleur: "#38bdf8", resume: "Ouvre au bon degré",
        icone: '<path d="M12 80H92" stroke="#121212" stroke-width="5" stroke-dasharray="9 8"/><path d="M12 80L70 16" stroke="#121212" stroke-width="7" stroke-linecap="round"/><path d="M50 80A38 38 0 0 0 38 52" fill="none" stroke="#121212" stroke-width="5"/>',
        aide: corse => corse ? "Tourne la barre dans le sens inverse des aiguilles d'une montre. L'angle fait plus d'un tour ! Relâche pour valider." : "Tourne la barre dans le sens inverse des aiguilles d'une montre jusqu'à l'angle demandé. Relâche pour valider.",
        jouer(m, corse, fin) {
            let but; do { but = corse ? entier(380, 700) : entier(20, 340); } while (but % 45 < 5 || but % 45 > 40);
            m.solution = but;
            const cx = L / 2, cy = 195, r = 135;
            let angle = 0, avant = null;
            const bout = (a, k = r) => [cx + k * Math.cos(a * Math.PI / 180), cy - k * Math.sin(a * Math.PI / 180)];
            // Spirale : on voit combien de tours ont été faits
            const spirale = (a, couleur, base) => { const n = Math.max(2, Math.ceil(a / 4)); trait(Array.from({length: n + 1}, (_, i) => bout(a * i / n, base + a * i / n / 14)), couleur, 4); };
            const dessiner = () => {
                effacer(); texte(`${but}°`, 56, 48, 38);
                trait([[cx, cy], [cx + r + 25, cy]], "#9ca3af", 3, [8, 8]); spirale(angle, "#0284c7", 34);
                trait([[cx, cy], bout(angle)], NOIR, 6); disque(...bout(angle), 15, NOIR); disque(cx, cy, 7, NOIR);
            };
            dessiner();
            glisser(m, ([x, y], debut) => {
                const a = Math.atan2(cy - y, x - cx) * 180 / Math.PI;
                if (!debut) { let d = a - avant; d -= 360 * Math.round(d / 360); angle = borner(angle + d, 0, 760); }
                avant = a; dessiner();
            }, () => {
                if (angle < 5) return;
                const ecart = Math.abs(angle - but);
                dessiner(); trait([[cx, cy], bout(but, r + 12)], VERT, 6);
                fin(ecart, corse ? 14 : 8, `Tu as fait ${Math.round(angle)}° au lieu de ${but}°.`);
            });
        },
    },

    tempo: {
        nom: "Tempo", famille: "classiques", couleur: "#f472b6", resume: "Garde le rythme",
        icone: '<path d="M10 50V50M26 30V70M42 12V88M58 30V70M74 12V88M90 38V62" stroke="#121212" stroke-width="8" stroke-linecap="round"/>',
        aide: corse => corse ? "Tape avec les 4 battements. Ensuite, tape 8 fois à contretemps, pile entre deux battements." : "Tape avec les 4 battements, puis continue seul 8 fois, au même rythme. Monte le son.",
        jouer(m, corse, fin) {
            const bpm = entier(75, 130), T = m.solution = 60000 / bpm, guides = [], seuls = [];
            let t0 = null, eclat = 0;
            const dessiner = mot => {
                effacer(); disque(L / 2, 160, 88 + 14 * eclat, eclat > 0.05 ? "#db2777" : NOIR); texte(mot, L / 2, 169, 28, "#fff");
                for (let i = 0; i < 8; i++) disque(L / 2 - 122.5 + i * 35, 315, 10, i < seuls.length ? "#db2777" : "#d4d4d4");
            };
            const terminer = () => {
                if (m.finie) return;
                // Le décalage habituel du joueur (écran, haut-parleur) est mesuré sur les battements guidés, puis retiré
                const ecarts = guides.map(t => { const d = t - t0; return d - T * Math.round(d / T); }).sort((a, b) => a - b);
                const retard = ecarts.length ? ecarts[ecarts.length >> 1] : 0, demi = corse ? T / 2 : 0;
                const fautes = seuls.map((t, i) => Math.abs(t - (t0 + (4 + i) * T + demi + retard)));
                while (fautes.length < 8) fautes.push(T / 2);
                const moyenne = fautes.reduce((a, b) => a + b, 0) / 8;
                let phrase = `En moyenne ${Math.round(moyenne)} millisecondes d'écart par frappe.`;
                if (seuls.length > 2) {
                    const mien = (seuls[seuls.length - 1] - seuls[0]) / (seuls.length - 1);
                    phrase += Math.abs(mien - T) < T * 0.02 ? " Tempo tenu !" : mien < T ? " Tu as accéléré." : " Tu as ralenti.";
                }
                dessiner("Fini"); fin(moyenne, corse ? 85 : 60, phrase);
            };
            const taper = ev => {
                if (t0 === null || m.finie) return;
                const t = ev.timeStamp || performance.now();
                if (t < t0 + 3.5 * T) { guides.push(t); return; }
                // À contretemps, une frappe posée sur le 4e battement en retard n'est pas encore une réponse
                if (corse && t < t0 + 4 * T) return;
                seuls.push(t); eclat = 1;
                if (seuls.length === 8) terminer();
            };
            dessiner("Prêt ?");
            m.ecouter("pointerdown", taper);
            m.ecouter("keydown", ev => { if (ev.code === "Space") { ev.preventDefault(); if (!ev.repeat) taper(ev); } }, document);
            commandes(el("button", {type: "button", class: "noir", onclick: ev => {
                ev.currentTarget.blur(); commandes(); reveillerSon();
                t0 = performance.now() + 900;
                for (let i = 0; i < 4; i++) { bip(i ? 660 : 880, (t0 + i * T - performance.now()) / 1000); m.plusTard(() => { eclat = 1; }, t0 + i * T - performance.now()); }
                m.plusTard(() => dire(corse ? "Maintenant seul, à contretemps !" : "Continue seul !"), 900 + 3.6 * T);
                m.plusTard(terminer, 900 + 14.5 * T);
                m.animer(() => { if (m.finie) return false; eclat *= 0.86; dessiner(performance.now() < t0 + 3.5 * T ? "Tape ici" : `${8 - seuls.length}`); return true; });
            }}, "Lancer les battements"));
        },
    },

    partage: {
        nom: "Partage", famille: "classiques", couleur: "#facc15", resume: "Coupe à la bonne fraction",
        icone: '<path d="M8 50H92" stroke="#121212" stroke-width="7" stroke-linecap="round"/><path d="M62 24V76" stroke="#121212" stroke-width="7" stroke-linecap="round"/><path d="M8 36V64M92 36V64" stroke="#121212" stroke-width="5" stroke-linecap="round"/>',
        aide: corse => corse ? "Place le repère à la fraction demandée. Attention, elle dépasse la ligne ! Relâche pour valider." : "Glisse le repère à la fraction demandée, en partant du bon côté. Relâche pour valider.",
        jouer(m, corse, fin) {
            const long = corse ? hasard(130, 175) : hasard(260, 340), y = 200, gauche = alea() < 0.5;
            let valeur, ecrit;
            if (corse) { const [a, b] = [[4, 3], [5, 3], [7, 4], [8, 5], [9, 5], [9, 7], [11, 8], [13, 7]][entier(0, 7)]; valeur = a / b; ecrit = `${a}/${b}`; }
            else if (alea() < 0.5) { const p = entier(6, 94); valeur = p / 100; ecrit = `${p} %`; }
            else { const [a, b] = [[1, 3], [2, 3], [2, 5], [3, 5], [1, 6], [5, 6], [2, 7], [3, 7], [5, 7], [3, 8], [5, 8], [7, 8], [2, 9], [7, 9]][entier(0, 13)]; valeur = a / b; ecrit = `${a}/${b}`; }
            const x0 = gauche ? (corse ? 25 : (L - long) / 2) : (corse ? L - 25 : (L + long) / 2), sens = gauche ? 1 : -1;
            const but = m.solution = x0 + sens * long * valeur;
            const dessiner = x => {
                effacer(); texte(ecrit, L / 2, 70, 46); texte(`en partant de la ${gauche ? "gauche" : "droite"}`, L / 2, 100, 18);
                trait([[x0, y], [x0 + sens * long, y]], NOIR, 6); trait([[x0, y - 14], [x0, y + 14]], NOIR, 6); trait([[x0 + sens * long, y - 14], [x0 + sens * long, y + 14]], NOIR, 6);
                disque(x0, y + 38, 6, NOIR);
                if (x !== null) { trait([[x, y - 34], [x, y + 34]], ROUGE, 5); disque(x, y - 40, 9, ROUGE); }
            };
            let x = null; dessiner(null);
            glisser(m, p => { x = borner(p[0], 4, L - 4); dessiner(x); }, () => {
                const ecart = Math.abs(x - but) / long;
                trait([[but, y - 34], [but, y + 34]], VERT, 5);
                fin(ecart, corse ? 0.1 : 0.05, `Tu as coupé à ${virgule((x - x0) * sens / long * 100)} % au lieu de ${virgule(valeur * 100)} %.`);
            });
        },
    },

    couleur: {
        pret: true, nom: "Couleur", famille: "inedits", couleur: "#c084fc", resume: "Retrouve-la de mémoire",
        icone: '<circle cx="36" cy="40" r="24" fill="#ef4444"/><circle cx="64" cy="40" r="24" fill="#2563eb"/><circle cx="50" cy="64" r="24" fill="#121212"/>',
        aide: () => "Retiens bien cette couleur : tu as 3 secondes. Ensuite, tu la recrées de mémoire.",
        jouer(m, corse, fin) {
            const but = m.solution = [entier(0, 359), entier(35, 90), entier(30, 72)], css = ([h, s, l]) => `hsl(${h} ${s}% ${l}%)`;
            const fond = (c, x = 0, l = L) => { ctx.fillStyle = css(c); ctx.fillRect(x, 0, l, H); };
            fond(but);
            m.plusTard(() => {
                const mien = [entier(0, 359), 60, 50];
                fond(mien); dire("À toi : règle les trois curseurs.");
                const curseur = (nom, i, max) => {
                    const c = el("input", {type: "range", min: 0, max, value: mien[i], id: "couleur-" + i});
                    c.addEventListener("input", () => { if (!m.finie) { mien[i] = Number(c.value); fond(mien); } });
                    return el("label", {class: "reglage"}, nom, c);
                };
                commandes(curseur("Teinte", 0, 359), curseur("Intensité", 1, 100), curseur("Lumière", 2, 100), el("button", {type: "button", class: "noir", onclick: () => {
                    fond(but, L / 2, L / 2); texte("La tienne", L / 4, H - 24, 20, mien[2] > 55 ? NOIR : "#fff"); texte("La vraie", L * 3 / 4, H - 24, 20, but[2] > 55 ? NOIR : "#fff");
                    const a = hslVersLab(...mien), b = hslVersLab(...but), ecart = Math.hypot(a[0] - b[0], a[1] - b[1], a[2] - b[2]);
                    fin(ecart, corse ? 26 : 20, ecart < 6 ? "Presque impossible à distinguer !" : ecart < 20 ? "La même famille, à une nuance près." : "Ta mémoire a repeint le mur.");
                }}, "Valider"));
            }, corse ? 1000 : 3000);
        },
    },

    moitie: {
        nom: "Moitié", famille: "inedits", couleur: "#f87171", resume: "Coupe en deux parts égales",
        icone: '<path d="M22 24L60 12 90 40 76 84 34 88 10 60Z" fill="#121212"/><path d="M34 4L64 98" stroke="#f87171" stroke-width="7"/>',
        aide: () => "Trace une ligne qui coupe la forme en deux parts de même taille. Relâche pour couper.",
        jouer(m, corse, fin) {
            const forme = patate(), {aire, centre} = aireEtCentre(forme);
            m.solution = centre;
            // Version corsée : la coupe doit passer par un point imposé, loin du centre
            const angle = hasard(0, 6), pivot = corse ? [centre[0] + 45 * Math.cos(angle), centre[1] + 45 * Math.sin(angle)] : null;
            if (corse) dire("Coupe la forme en deux parts égales. La ligne passe forcément par le point blanc.");
            const dessiner = () => { effacer(); remplir(forme, "#b91c1c"); if (pivot) { disque(...pivot, 11, NOIR); disque(...pivot, 7, "#fff"); } };
            const droite = (a, b, c) => { const d = Math.hypot(b[0] - a[0], b[1] - a[1]), u = [(b[0] - a[0]) / d * 600, (b[1] - a[1]) / d * 600]; trait([[a[0] - u[0], a[1] - u[1]], [a[0] + u[0], a[1] + u[1]]], c, 4); };
            let a = null, b = null; dessiner();
            glisser(m, (p, debut) => { if (debut) a = pivot || p; b = p; dessiner(); if (Math.hypot(b[0] - a[0], b[1] - a[1]) > 8) droite(a, b, NOIR); }, () => {
                if (Math.hypot(b[0] - a[0], b[1] - a[1]) < 30) { dessiner(); dire("Trace une ligne plus longue."); return; }
                const morceau = cote(forme, a, b), part = morceau.length > 2 ? aireEtCentre(morceau).aire / aire * 100 : 0;
                if (part < 1 || part > 99) { dessiner(); dire("Ta ligne doit traverser la forme. Recommence !"); return; }
                dessiner(); remplir(morceau, "#fca5a5"); droite(a, b, NOIR);
                fin(Math.abs(part - 50), 5, `Tu as coupé ${virgule(Math.max(part, 100 - part))} % contre ${virgule(Math.min(part, 100 - part))} %.`);
            });
        },
    },

    equilibre: {
        pret: true, nom: "Équilibre", famille: "inedits", couleur: "#2dd4bf", resume: "Trouve le centre",
        icone: '<path d="M8 34L44 22 92 30 74 54 24 52Z" fill="#121212"/><path d="M50 56L68 92H32Z" fill="#121212"/>',
        aide: () => "Imagine cette forme découpée dans du carton. Touche le point où elle tiendrait en équilibre sur un doigt.",
        jouer(m, corse, fin) {
            const forme = patate(), {centre} = aireEtCentre(forme);
            m.solution = centre;
            effacer(); remplir(forme, "#0f766e");
            if (corse) { dire("Retiens la forme : elle disparaît dans 2 secondes !"); m.plusTard(() => { if (!m.finie) { effacer(); dire("Où était son point d'équilibre ?"); } }, 2000); }
            m.ecouter("pointerdown", ev => {
                if (m.finie) return;
                const p = position(ev), ecart = Math.hypot(p[0] - centre[0], p[1] - centre[1]);
                effacer(); remplir(forme, "#0f766e"); trait([p, centre], "#fff", 3); disque(...centre, 9, "#4ade80"); disque(...p, 8, ROUGE);
                fin(ecart, corse ? 26 : 18, ecart < 6 ? "Elle ne bouge pas d'un millimètre !" : ecart < 25 ? "Elle penche un peu, mais elle tient." : "Et… elle tombe par terre.");
            });
        },
    },

    taille: {
        pret: true, nom: "Taille", famille: "inedits", couleur: "#a3e635", resume: "Regonfle le même cercle",
        icone: '<circle cx="50" cy="50" r="40" fill="none" stroke="#121212" stroke-width="5" stroke-dasharray="8 9"/><circle cx="50" cy="50" r="22" fill="#121212"/>',
        aide: () => "Retiens la taille de ce cercle.",
        jouer(m, corse, fin) {
            const but = m.solution = hasard(45, 150), vitesse = corse ? 150 : 75;
            effacer(); disque(L / 2, H / 2, but, "#4d7c0f");
            m.plusTard(() => {
                let r = 6, gonfle = false, avant = 0;
                const dessiner = () => { effacer(); disque(L / 2, H / 2, r, NOIR); };
                dessiner(); dire("Maintiens le doigt appuyé pour gonfler. Relâche à la bonne taille !");
                const lacher = () => {
                    if (!gonfle || m.finie) return;
                    gonfle = false;
                    if (r < 12) return;
                    const ecart = Math.abs(r - but) / but;
                    dessiner(); ctx.strokeStyle = "#65a30d"; ctx.lineWidth = 5; ctx.beginPath(); ctx.arc(L / 2, H / 2, but, 0, 7); ctx.stroke();
                    fin(ecart, 0.1, ecart < 0.02 ? "Exactement la même taille !" : `Ton cercle est ${virgule(ecart * 100)} % trop ${r > but ? "grand" : "petit"}.`);
                };
                const gonfler = () => { if (gonfle || m.finie) return; gonfle = true; avant = performance.now(); m.animer(() => {
                    if (!gonfle) return false;
                    const t = performance.now(); r = Math.min(178, r + vitesse * (t - avant) / 1000); avant = t; dessiner(); return true;
                }); };
                m.ecouter("pointerdown", gonfler); m.ecouter("pointerup", lacher, window); m.ecouter("pointercancel", lacher, window);
                m.ecouter("contextmenu", ev => ev.preventDefault());
                m.ecouter("keydown", ev => { if (ev.code === "Space") { ev.preventDefault(); if (!ev.repeat) gonfler(); } }); m.ecouter("keyup", ev => { if (ev.code === "Space") lacher(); });
            }, corse ? 1000 : 2000);
        },
    },

    mosaique: {
        pret: true, nom: "Mosaïque", famille: "inedits", couleur: "#818cf8", resume: "Quelle part de noir ?",
        icone: '<g fill="#121212"><path d="M10 10h20v20H10zM50 10h20v20H50zM30 30h20v20H30zM70 30h20v20H70zM10 50h20v20H10zM30 70h20v20H30zM50 50h20v20H50zM70 70h20v20H70z"/></g>',
        aide: corse => `Une mosaïque s'affiche ${corse ? "1 seconde" : "2 secondes"}. Estime quel pourcentage des cases est noir.`,
        jouer(m, corse, fin) {
            const cols = 20, rangs = 18, n = cols * rangs, noires = Math.round(n * hasard(0.12, 0.88)), pct = m.solution = noires / n * 100;
            const cases = Array.from({length: n}, (_, i) => i < noires);
            for (let i = n - 1; i > 0; i--) { const j = entier(0, i); [cases[i], cases[j]] = [cases[j], cases[i]]; }
            const dessiner = () => { effacer(); cases.forEach((c, i) => { ctx.fillStyle = c ? NOIR : "#c7d2fe"; ctx.fillRect(i % cols * 20, Math.floor(i / cols) * 20, 20, 20); }); };
            dessiner();
            m.plusTard(() => {
                const c = el("input", {type: "range", min: 0, max: 100, value: 50, id: "reponse-mosaique"});
                const montrer = () => { effacer(); texte(`${c.value} %`, L / 2, H / 2 + 24, 76); };
                c.addEventListener("input", () => { if (!m.finie) montrer(); });
                montrer(); dire("Règle le pourcentage de cases noires.");
                commandes(el("label", {class: "reglage"}, "Noir", c), el("button", {type: "button", class: "noir", onclick: () => {
                    dessiner(); fin(Math.abs(c.value - pct), 8, `Il y avait ${virgule(pct)} % de noir. Tu as dit ${c.value} %.`);
                }}, "Valider"));
            }, corse ? 1000 : 2000);
        },
    },

    suite: {
        pret: true, nom: "Suite", famille: "tete", couleur: "#fca5a5", resume: "Répète les couleurs",
        icone: '<g><path d="M8 8h38v38H8z" fill="#dc2626"/><path d="M54 8h38v38H54z" fill="#1d4ed8"/><path d="M8 54h38v38H8z" fill="#15803d"/><path d="M54 54h38v38H54z" fill="#121212"/></g>',
        aide: corse => `Regarde les cases s'allumer, puis touche-les dans le même ordre. La suite s'allonge à chaque tour${corse ? ", et elle va vite" : ""}.`,
        jouer(m, corse, fin) {
            const maxi = corse ? 9 : 8, rythme = corse ? 330 : 480, ordre = m.solution = Array.from({length: maxi}, () => entier(0, 3));
            const cases = [["#b91c1c", "#fca5a5", 262], ["#1d4ed8", "#93c5fd", 330], ["#15803d", "#86efac", 392], ["#a16207", "#fde047", 523]];
            let longueur = corse ? 5 : 4, rendu = -1, reussie = 0;
            const dessiner = allumee => {
                effacer();
                cases.forEach(([fonce, clair], i) => { ctx.fillStyle = i === allumee ? clair : fonce; ctx.beginPath(); ctx.roundRect(24 + i % 2 * 180, 4 + (i >> 1) * 180, 172, 172, 18); ctx.fill(); });
            };
            const allumer = i => { dessiner(i); bip(cases[i][2], 0, 0.2); m.plusTard(() => dessiner(), Math.min(260, rythme * 0.6)); };
            const montrer = () => {
                rendu = -1; dessiner(); dire(`Regarde bien : ${longueur} couleurs.`);
                for (let i = 0; i < longueur; i++) m.plusTard(() => allumer(ordre[i]), 600 + i * rythme);
                m.plusTard(() => { rendu = 0; dire("À toi !"); }, 600 + longueur * rythme);
            };
            m.ecouter("pointerdown", ev => {
                if (m.finie || rendu < 0) return;
                const [x, y] = position(ev), i = (x > L / 2 ? 1 : 0) + (y > H / 2 ? 2 : 0);
                allumer(i);
                if (i !== ordre[rendu]) { const n = Math.max(reussie, rendu); return fin(enPoints(100 * n / maxi), 1, `Raté ! Tu as retenu ${n} couleur${n > 1 ? "s" : ""} sur ${maxi}.`); }
                if (++rendu < longueur) return;
                reussie = longueur;
                if (longueur === maxi) return fin(0, 1, `Sans faute, jusqu'à ${maxi} couleurs !`);
                longueur++; rendu = -1; m.plusTard(montrer, 600);
            });
            montrer();
        },
    },

    chiffres: {
        pret: true, nom: "Chiffres", famille: "tete", couleur: "#7dd3fc", resume: "Retiens le nombre",
        icone: '<g fill="#121212" font-family="sans-serif" font-weight="800" font-size="40"><text x="6" y="46">47</text><text x="48" y="88">19</text></g>',
        aide: corse => `Un nombre de ${corse ? 9 : 7} chiffres s'affiche 3 secondes. Retiens-le, puis écris-le.`,
        jouer(m, corse, fin) {
            const n = corse ? 9 : 7, nombre = m.solution = Array.from({length: n}, (_, i) => entier(i ? 0 : 1, 9)).join("");
            effacer(); texte(nombre, L / 2, H / 2 + 20, 58);
            m.plusTard(() => {
                effacer(); texte("Alors ?", L / 2, H / 2, 40);
                const champ = el("input", {inputmode: "numeric", autocomplete: "off", maxlength: n, "aria-label": "Le nombre retenu"});
                const valider = () => {
                    const v = champ.value.replace(/\D/g, "");
                    if (!v || m.finie) return;
                    const bons = [...nombre].filter((c, i) => c === v[i]).length;
                    effacer(); texte(nombre, L / 2, H / 2 - 20, 58, VERT); texte(v, L / 2, H / 2 + 50, 58, v === nombre ? VERT : ROUGE);
                    fin(enPoints(100 * (bons / n) ** 1.5), 1, bons === n ? "Tout juste !" : `${bons} chiffre${bons > 1 ? "s" : ""} sur ${n} à la bonne place.`);
                };
                champ.addEventListener("keydown", ev => { if (ev.key === "Enter") valider(); });
                commandes(el("div", {class: "nombre"}, champ, el("button", {type: "button", class: "noir", onclick: valider}, "Valider")));
                champ.focus({preventScroll: true});
            }, 3000);
        },
    },

    cachette: {
        pret: true, nom: "Cachette", famille: "tete", couleur: "#fdba74", resume: "Où était l'étoile ?",
        icone: '<path d="M50 8L61 38H93L67 57 77 88 50 69 23 88 33 57 7 38H39Z" fill="none" stroke="#121212" stroke-width="6" stroke-dasharray="9 7"/>',
        aide: corse => `Retiens où se trouve chaque forme : tu as ${corse ? 3 : 4} secondes. Ensuite, on t'en demande trois.`,
        jouer(m, corse, fin) {
            const branche = (n, r1, r2) => Array.from({length: n}, (_, i) => { const r = i % 2 ? r2 : r1, a = -Math.PI / 2 + i * 2 * Math.PI / n; return [r * Math.cos(a), r * Math.sin(a)]; });
            const FORMES = [["le rond", "#dc2626", null], ["le carré", "#1d4ed8", [[-19, -19], [19, -19], [19, 19], [-19, 19]]], ["le triangle", "#15803d", branche(3, 26, 26)], ["l'étoile", "#a16207", branche(10, 27, 11)],
                ["le losange", "#7e22ce", branche(4, 27, 27)], ["la croix", "#0f766e", [[-8, -23], [8, -23], [8, -8], [23, -8], [23, 8], [8, 8], [8, 23], [-8, 23], [-8, 8], [-23, 8], [-23, -8], [-8, -8]]],
                ["l'hexagone", "#be185d", branche(6, 25, 25)], ["la barre", "#121212", [[-28, -7], [28, -7], [28, 7], [-28, 7]]]];
            const choisies = FORMES.slice(), formes = [];
            while (choisies.length > (corse ? 8 : 6)) choisies.splice(entier(0, choisies.length - 1), 1);
            for (const [nom, couleur, pts] of choisies) { let x, y, k = 0; do { x = hasard(36, L - 36); y = hasard(36, H - 36); } while (++k < 400 && formes.some(f => Math.hypot(f.x - x, f.y - y) < 78)); formes.push({nom, couleur, pts, x, y}); }
            const cibles = m.solution = []; while (cibles.length < 3) { const f = formes[entier(0, formes.length - 1)]; if (!cibles.includes(f)) cibles.push(f); }
            const poser = f => f.pts ? remplir(f.pts.map(([a, b]) => [a + f.x, b + f.y]), f.couleur) : disque(f.x, f.y, 22, f.couleur);
            effacer(); formes.forEach(poser);
            m.plusTard(() => {
                const touches = [], demander = () => { effacer(); texte("?", L / 2, H / 2 + 20, 60, "#d4d4d4"); touches.forEach(p => disque(...p, 6, "#9ca3af")); dire(`Touche l'endroit où était ${cibles[touches.length].nom}.`); };
                demander();
                m.ecouter("pointerdown", ev => {
                    if (m.finie) return;
                    touches.push(position(ev));
                    if (touches.length < 3) return demander();
                    effacer(); formes.forEach(poser);
                    const ecarts = cibles.map((f, i) => { trait([touches[i], [f.x, f.y]], ROUGE, 3, [5, 5]); disque(...touches[i], 7, ROUGE); return Math.max(0, Math.hypot(touches[i][0] - f.x, touches[i][1] - f.y) - 15); });
                    const moyen = ecarts.reduce((a, b) => a + b, 0) / 3;
                    fin(moyen, corse ? 65 : 45, moyen < 8 ? "Mémoire photographique !" : moyen < 50 ? "Tu avais presque tout retenu." : "Elles ont dû bouger… ou pas.");
                });
            }, corse ? 3000 : 4000);
        },
    },

    grille: {
        pret: true, nom: "Grille", famille: "tete", couleur: "#86efac", resume: "Rallume les bonnes cases",
        icone: '<g fill="none" stroke="#121212" stroke-width="5"><path d="M10 10h80v80H10zM37 10v80M63 10v80M10 37h80M10 63h80"/></g><path d="M37 10h26v27H37zM63 63h27v27H63zM10 37h27v26H10z" fill="#121212"/>',
        aide: corse => `${corse ? 8 : 6} cases s'allument pendant 2 secondes. Retrouve-les toutes.`,
        jouer(m, corse, fin) {
            const n = corse ? 5 : 4, k = corse ? 8 : 6, t = 320 / n, x0 = 40, y0 = 20, bonnes = m.solution = new Set(), mes = new Set();
            while (bonnes.size < k) bonnes.add(entier(0, n * n - 1));
            const dessiner = couleur => { effacer(); for (let i = 0; i < n * n; i++) { ctx.fillStyle = couleur(i); ctx.beginPath(); ctx.roundRect(x0 + i % n * t + 3, y0 + Math.floor(i / n) * t + 3, t - 6, t - 6, 9); ctx.fill(); } };
            const vide = "#d4d4d4";
            dessiner(i => bonnes.has(i) ? NOIR : vide);
            m.plusTard(() => {
                const maj = () => { dessiner(i => mes.has(i) ? NOIR : vide); valider.disabled = mes.size !== k; dire(mes.size < k ? `Touche les cases : encore ${k - mes.size}.` : "Valide, ou retouche une case pour l'enlever."); };
                const valider = el("button", {type: "button", class: "noir", onclick: () => {
                    if (m.finie) return;
                    const justes = [...mes].filter(i => bonnes.has(i)).length;
                    dessiner(i => bonnes.has(i) ? (mes.has(i) ? VERT : "#86efac") : mes.has(i) ? ROUGE : vide);
                    fin(enPoints(100 * (justes / k) ** 1.5), 1, justes === k ? "Toutes retrouvées !" : `${justes} case${justes > 1 ? "s" : ""} sur ${k}.`);
                }}, "Valider");
                m.ecouter("pointerdown", ev => {
                    const [x, y] = position(ev), c = Math.floor((x - x0) / t), l = Math.floor((y - y0) / t), i = l * n + c;
                    if (m.finie || c < 0 || c >= n || l < 0 || l >= n) return;
                    if (mes.has(i)) mes.delete(i); else if (mes.size < k) mes.add(i);
                    maj();
                });
                commandes(valider); maj();
            }, 2000);
        },
    },

    cercle: {
        nom: "Cercle", famille: "tete", couleur: "#f0abfc", resume: "Trace un rond parfait",
        icone: '<path d="M50 12C76 10 90 30 88 52S70 90 48 88 10 70 12 48 30 13 50 12" fill="none" stroke="#121212" stroke-width="7" stroke-linecap="round"/>',
        aide: corse => corse ? "Trace un cercle parfait à main levée, d'un seul trait, avec le point noir pile au centre." : "Trace un cercle parfait à main levée, d'un seul trait. Relâche quand il est fermé.",
        jouer(m, corse, fin) {
            const centre = corse ? [hasard(150, 250), hasard(150, 210)] : null;
            let pts = [];
            const dessiner = () => { effacer(); if (centre) disque(...centre, 7, NOIR); if (pts.length > 1) trait(pts, "#a21caf", 5); };
            dessiner();
            glisser(m, (p, debut) => { if (debut) pts = []; pts.push(p); dessiner(); }, () => {
                const rate = t => { pts = []; dessiner(); dire(t); };
                if (pts.length < 8) return rate("Trace un cercle entier, sans lever le doigt.");
                // Centre de la forme tracée, puis écart de chaque point au rayon moyen
                const c = centre || aireEtCentre(pts).centre, rayons = pts.map(p => Math.hypot(p[0] - c[0], p[1] - c[1])), r = rayons.reduce((a, b) => a + b, 0) / rayons.length;
                let tour = 0;
                pts.forEach((p, i) => { if (!i) return; let d = Math.atan2(p[1] - c[1], p[0] - c[0]) - Math.atan2(pts[i - 1][1] - c[1], pts[i - 1][0] - c[0]); d -= 2 * Math.PI * Math.round(d / (2 * Math.PI)); tour += d; });
                if (r < 40) return rate("Trop petit ! Fais un cercle plus grand.");
                if (Math.abs(tour) < 5.6) return rate("Il n'est pas fermé. Recommence !");
                const ecart = Math.sqrt(rayons.reduce((s, v) => s + (v - r) ** 2, 0) / rayons.length) / r * 100, trou = Math.hypot(pts[0][0] - pts.at(-1)[0], pts[0][1] - pts.at(-1)[1]) / r * 5;
                m.solution = r; ctx.strokeStyle = VERT; ctx.lineWidth = 3; ctx.beginPath(); ctx.arc(...c, r, 0, 7); ctx.stroke();
                fin(ecart + Math.max(0, trou - 1), corse ? 9 : 6, ecart < 2.5 ? "Un compas n'aurait pas fait mieux." : `Ton cercle s'écarte de ${virgule(ecart)} % en moyenne.`);
            });
        },
    },

    reflexe: {
        pret: true, nom: "Réflexe", famille: "tete", couleur: "#bef264", resume: "Touche dès que c'est vert",
        icone: '<path d="M58 6L20 56H46L38 94 80 40H54Z" fill="#121212"/>',
        aide: corse => corse ? "Touche l'écran dès qu'il devient vert. Attention, l'orange est un piège ! Trois essais." : "Touche l'écran dès qu'il devient vert, le plus vite possible. Trois essais.",
        jouer(m, corse, fin) {
            const essais = m.solution = Array.from({length: 3}, () => ({attente: hasard(1200, 3200), piege: corse && alea() < 0.7})), temps = [];
            let vert = null, attend = false;
            const fond = (c, t, couleur = "#fff") => { ctx.fillStyle = c; ctx.fillRect(0, 0, L, H); texte(t, L / 2, H / 2 + 10, 34, couleur); };
            const essayer = () => {
                const i = temps.length, e = essais[i]; vert = null; attend = true;
                fond("#991b1b", "Attends…");
                if (e.piege) { m.plusTard(() => { if (attend && temps.length === i) fond("#ea580c", "Attends…"); }, e.attente * 0.45); }
                m.plusTard(() => { if (!attend || temps.length !== i) return; fond("#22c55e", "Touche !", NOIR); vert = performance.now(); }, e.attente);
            };
            const noter = (ms, message) => {
                temps.push(ms); attend = false; fond("#262626", message); dire(`Essai ${temps.length} sur 3.`);
                if (temps.length < 3) return m.plusTard(essayer, 1000);
                const moyen = temps.reduce((a, b) => a + b, 0) / 3;
                fin(Math.max(0, moyen - 260), 150, `${Math.round(moyen)} millisecondes en moyenne${temps.includes(800) ? ", faux départs compris" : ""}.`);
            };
            m.ecouter("pointerdown", () => { if (m.finie || !attend) return; if (vert === null) noter(800, "Trop tôt !"); else { const ms = Math.min(800, performance.now() - vert); noter(ms, `${Math.round(ms)} ms`); } });
            essayer();
        },
    },

    chrono: {
        nom: "Chrono", famille: "tete", couleur: "#fcd34d", resume: "Arrête au bon moment",
        icone: '<circle cx="50" cy="56" r="34" fill="none" stroke="#121212" stroke-width="7"/><path d="M50 56V34M42 8H58" stroke="#121212" stroke-width="7" stroke-linecap="round"/>',
        aide: corse => corse ? "Compte dans ta tête et arrête le chrono au temps demandé. Il est caché dès le départ." : "Arrête le chrono au temps demandé. Il se cache au bout de 2 secondes.",
        jouer(m, corse, fin) {
            const but = m.solution = entier(corse ? 80 : 50, corse ? 140 : 90) / 10;
            const dessiner = (t, c = NOIR) => { effacer(); texte(`Objectif : ${virgule(but)} s`, L / 2, 70, 30); texte(t, L / 2, 220, 74, c); };
            dessiner("0,0");
            const b = el("button", {type: "button", class: "noir", onclick: () => {
                const debut = performance.now();
                m.animer(t => { if (m.finie) return false; dessiner(!corse && t < 2 ? virgule(t) : "?"); return true; });
                const stop = el("button", {type: "button", class: "noir", onclick: () => {
                    const t = (performance.now() - debut) / 1000;
                    if (m.finie || t < 0.5) return;
                    const e = Math.abs(t - but);
                    m.finie = true; dessiner(virgule(t, 2), e < 0.3 ? VERT : ROUGE);
                    fin(e / but, 0.09, e < 0.1 ? "Réglé comme une horloge !" : `${virgule(e, 2)} seconde trop ${t < but ? "tôt" : "tard"}.`);
                }}, "Stop");
                commandes(stop); stop.focus({preventScroll: true});
            }}, "Démarrer");
            commandes(b);
        },
    },

    calcul: {
        pret: true, nom: "Calcul", famille: "tete", couleur: "#c4b5fd", resume: "20 secondes de calcul",
        icone: '<path d="M10 28H42M26 12V44M60 28H90M14 60L38 84M38 60L14 84M60 66H90M60 80H90" stroke="#121212" stroke-width="7" stroke-linecap="round"/>',
        aide: () => "Tu as 20 secondes pour trouver un maximum de bonnes réponses. Une erreur retire un point.",
        jouer(m, corse, fin) {
            const but = corse ? 8 : 10, liste = m.solution = Array.from({length: 60}, () => {
                const s = entier(0, 2), [a, b] = s === 2 ? (corse ? [entier(4, 12), entier(6, 13)] : [entier(2, 9), entier(2, 9)]) : corse ? [entier(24, 89), entier(13, 79)] : [entier(6, 40), entier(3, 19)];
                const [x, y] = s === 1 && b > a ? [b, a] : [a, b], v = s === 0 ? x + y : s === 1 ? x - y : x * y, faux = new Set();
                while (faux.size < 2) { const f = v + [-10, -2, -1, 1, 2, 10][entier(0, 5)]; if (f >= 0) faux.add(f); }
                const choix = [...faux]; choix.splice(entier(0, 2), 0, v);
                return {texte: `${x} ${"+−×"[s]} ${y}`, v, choix};
            });
            let i = 0, net = 0, reste = 20, debut = performance.now();
            const dessiner = () => { effacer(); texte(liste[i].texte, L / 2, 190, 68); texte(`${net} point${Math.abs(net) > 1 ? "s" : ""}`, L / 2, 320, 26); ctx.fillStyle = "#7c3aed"; ctx.fillRect(0, 0, L * reste / 20, 12); };
            const poser = () => commandes(el("div", {class: "cote"}, ...liste[i].choix.map(c => el("button", {type: "button", class: "noir", onclick: () => {
                if (m.finie) return;
                const juste = c === liste[i].v; net += juste ? 1 : -1; bip(juste ? 660 : 180, 0, 0.1); i++; poser(); dessiner();
            }}, String(c)))));
            poser();
            m.animer(() => {
                if (m.finie) return false;
                reste = 20 - (performance.now() - debut) / 1000;
                if (reste > 0) { dessiner(); return true; }
                m.finie = true; reste = 0; dessiner(); fin(Math.max(0, but - net), but * 0.45, `${net} point${Math.abs(net) > 1 ? "s" : ""} en 20 secondes.`);
                return false;
            });
        },
    },

    intrus: {
        pret: true, nom: "Intrus", famille: "tete", couleur: "#67e8f9", resume: "La case d'une autre teinte",
        icone: '<g fill="#121212"><path d="M8 8h24v24H8zM38 8h24v24H38zM68 8h24v24H68zM8 38h24v24H8zM68 38h24v24H68zM8 68h24v24H8zM38 68h24v24H38zM68 68h24v24H68z"/></g><path d="M38 38h24v24H38z" fill="#fff"/>',
        aide: () => "Une case n'a pas tout à fait la même couleur que les autres. Trouves-en un maximum en 20 secondes. Une erreur coûte 2 secondes.",
        jouer(m, corse, fin) {
            const but = corse ? 11 : 13, tours = m.solution = Array.from({length: 40}, (_, k) => {
                const n = Math.min(7, 3 + Math.floor((k + (corse ? 3 : 0)) / 3));
                return {n, i: entier(0, n * n - 1), teinte: entier(0, 359), ecart: Math.max(4, (corse ? 13 : 18) - k) * (alea() < 0.5 ? 1 : -1)};
            });
            let k = 0, echeance = performance.now() + 20000;
            const t = () => (H - 40) / tours[k].n, x0 = (L - (H - 40)) / 2;
            const dessiner = () => {
                const {n, i, teinte, ecart} = tours[k], reste = Math.max(0, echeance - performance.now());
                effacer(); ctx.fillStyle = "#0891b2"; ctx.fillRect(0, 0, L * reste / 20000, 12);
                for (let c = 0; c < n * n; c++) { ctx.fillStyle = `hsl(${teinte} 65% ${50 + (c === i ? ecart : 0)}%)`; ctx.beginPath(); ctx.roundRect(x0 + c % n * t() + 2, 30 + Math.floor(c / n) * t() + 2, t() - 4, t() - 4, 7); ctx.fill(); }
            };
            m.ecouter("pointerdown", ev => {
                if (m.finie) return;
                const [x, y] = position(ev), {n, i} = tours[k], c = Math.floor((x - x0) / t()), l = Math.floor((y - 30) / t());
                if (c < 0 || c >= n || l < 0 || l >= n) return;
                if (l * n + c === i) { k++; bip(660, 0, 0.08); } else { echeance -= 2000; bip(180, 0, 0.15); }
            });
            m.animer(() => {
                if (m.finie) return false;
                dessiner();
                if (performance.now() < echeance && k < 39) return true;
                m.finie = true; fin(Math.max(0, but - k), but * 0.4, `${k} intrus démasqué${k > 1 ? "s" : ""}.`);
                return false;
            });
        },
    },

    ordre: {
        pret: true, nom: "Ordre", famille: "tete", couleur: "#fda4af", resume: "Touche-les dans l'ordre",
        icone: '<g fill="#121212" font-family="sans-serif" font-weight="800" font-size="36"><text x="8" y="40">3</text><text x="62" y="34">1</text><text x="36" y="66">4</text><text x="66" y="92">2</text></g>',
        aide: corse => corse ? "Touche les nombres à l'envers, de 16 à 1, le plus vite possible. Une erreur coûte 1 seconde." : "Touche les nombres dans l'ordre, de 1 à 12, le plus vite possible. Une erreur coûte 1 seconde.",
        jouer(m, corse, fin) {
            const cols = 4, rangs = corse ? 4 : 3, n = cols * rangs, nombres = m.solution = Array.from({length: n}, (_, i) => i + 1), l = 96, h = 340 / rangs;
            for (let i = n - 1; i > 0; i--) { const j = entier(0, i); [nombres[i], nombres[j]] = [nombres[j], nombres[i]]; }
            let suivant = corse ? n : 1, malus = 0, faute = -1; const debut = performance.now();
            const dessiner = () => { effacer(); nombres.forEach((v, i) => {
                const fait = corse ? v > suivant : v < suivant, x = 8 + i % cols * l, y = 10 + Math.floor(i / cols) * h;
                ctx.fillStyle = i === faute ? "#fca5a5" : fait ? "#e5e5e5" : NOIR; ctx.beginPath(); ctx.roundRect(x + 4, y + 4, l - 8, h - 8, 12); ctx.fill();
                texte(String(v), x + l / 2, y + h / 2 + 11, 32, fait ? "#a3a3a3" : "#fff");
            }); };
            dessiner();
            m.ecouter("pointerdown", ev => {
                const [x, y] = position(ev), c = Math.floor((x - 8) / l), r = Math.floor((y - 10) / h), i = r * cols + c;
                if (m.finie || c < 0 || c >= cols || r < 0 || r >= rangs) return;
                if (nombres[i] !== suivant) { malus++; faute = i; bip(180, 0, 0.12); dessiner(); m.plusTard(() => { faute = -1; dessiner(); }, 250); return; }
                suivant += corse ? -1 : 1; bip(520 + 20 * n - 20 * Math.abs(suivant), 0, 0.06); dessiner();
                if (suivant >= 1 && suivant <= n) return;
                const t = (performance.now() - debut) / 1000 + malus;
                fin(Math.max(0, t - (corse ? 13 : 8)), corse ? 10 : 7, `Fini en ${virgule(t)} secondes${malus ? `, dont ${malus} de pénalité` : ""}.`);
            });
        },
    },
};

const mention = s => s >= 95 ? "Œil bionique. Qui peut faire mieux ?" : s >= 85 ? "Énorme !" : s >= 70 ? "Très solide." : s >= 50 ? "Pas mal, mais ça se rejoue." : s >= 30 ? "Tes sens dormaient encore." : "On va dire que c'était l'échauffement.";

function confettis() {
    if (calme) return;
    const auPif = (a, b) => a + Math.random() * (b - a);  // sans toucher au tirage du jour
    const toile = el("canvas", {id: "confettis"}), c = toile.getContext("2d"), debut = performance.now();
    document.body.append(toile); toile.width = innerWidth; toile.height = innerHeight;
    const bouts = Array.from({length: 120}, () => ({x: innerWidth / 2, y: innerHeight * 0.4, vx: auPif(-9, 9), vy: auPif(-15, -4), a: auPif(0, 6), c: Object.values(JEUX)[Math.floor(auPif(0, 20))].couleur}));
    (function image() {
        c.clearRect(0, 0, toile.width, toile.height);
        for (const b of bouts) { b.vy += 0.35; b.x += b.vx; b.y += b.vy; b.a += 0.1; c.save(); c.translate(b.x, b.y); c.rotate(b.a); c.fillStyle = b.c; c.fillRect(-6, -3, 12, 7); c.restore(); }
        if (performance.now() - debut < 2500) requestAnimationFrame(image); else toile.remove();
    })();
}
