// Détecteur de chance : rejoue le moteur (choix des indicateurs compris) sur de faux historiques.
// Faux historique = les mêmes hausses et baisses, décalées dans le temps par rotation : le lien avec les indicateurs est cassé.
// Entrée : CSV « jour,futur,indicateur1,...,debut_de_semestre » préparé par detecteur.py (noms en ordre alphabétique).
#include <algorithm>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <fstream>
#include <numeric>
#include <sstream>
#include <string>
#include <vector>
using namespace std;

const int NB = 5, H = 90;
const double SEUIL = 0.2;
int n, C;
vector<int> jour, semestres;          // jour de chaque ligne; jour de chaque date de choix
vector<vector<double>> F;             // F[c][i]
vector<vector<int>> ordre;            // lignes valides de chaque indicateur, triées par valeur

// AUC des lignes marquées dans `partie` (1 ou 2), parcourues en ordre de valeur, ex aequo au rang moyen.
void auc2(int c, const vector<char>& partie, const vector<char>& up, double out[2]) {
    double somme[2] = {0, 0}, n1[2] = {0, 0}, tot[2] = {0, 0};
    const vector<int>& o = ordre[c];
    for (size_t a = 0; a < o.size();) {
        size_t b = a;
        double k[2] = {0, 0}, k1[2] = {0, 0};
        for (; b < o.size() && F[c][o[b]] == F[c][o[a]]; b++) {
            int i = o[b], q = partie[i];
            if (q) { k[q - 1]++; k1[q - 1] += up[i]; }
        }
        for (int q = 0; q < 2; q++) {
            somme[q] += k1[q] * (tot[q] + (k[q] + 1) / 2);
            tot[q] += k[q];
            n1[q] += k1[q];
        }
        a = b;
    }
    for (int q = 0; q < 2; q++) {
        double n0 = tot[q] - n1[q];
        out[q] = (n1[q] && n0) ? (somme[q] - n1[q] * (n1[q] + 1) / 2) / (n1[q] * n0) : 0.5;
    }
}

struct Resultat { double auc, favorable; };

Resultat essai(const vector<double>& futur) {
    vector<char> up(n), partie(n);
    for (int i = 0; i < n; i++) up[i] = futur[i] > 0;
    vector<double> S(n, NAN);
    for (size_t k = 0; k < semestres.size(); k++) {
        int t = semestres[k], fin = k + 1 < semestres.size() ? semestres[k + 1] : 1 << 30;
        struct Note { double force; int c, sens; };
        vector<Note> notes;
        for (int c = 0; c < C; c++) {
            vector<int> z;
            for (int i = 0; i < n && jour[i] < t - (H + 1); i++)
                if (!isnan(F[c][i]) && !isnan(futur[i])) z.push_back(i);
            if (z.size() < 700) continue;
            fill(partie.begin(), partie.end(), 0);
            for (size_t j = 0; j < z.size(); j++) partie[z[j]] = j < z.size() / 2 ? 1 : 2;
            double a[2];
            auc2(c, partie, up, a);
            double x = a[0] - 0.5, y = a[1] - 0.5;
            if (x * y > 0) notes.push_back({min(fabs(x), fabs(y)), c, x > 0 ? 1 : -1});
        }
        sort(notes.begin(), notes.end(), [](const Note& a, const Note& b) { return a.force != b.force ? a.force > b.force : a.c > b.c; });
        if (notes.size() > NB) notes.resize(NB);
        vector<double> total(n, 0);
        vector<int> combien(n, 0);
        for (const Note& v : notes) {
            vector<double> ref;
            for (int i : ordre[v.c]) if (jour[i] < t - (H + 1)) ref.push_back(F[v.c][i]);
            for (int i = 0; i < n; i++) {
                if (jour[i] < t || jour[i] >= fin || isnan(F[v.c][i])) continue;
                double rang = lower_bound(ref.begin(), ref.end(), F[v.c][i]) - ref.begin();
                double vote = v.sens * (rang / ref.size() - 0.5) * 2;
                total[i] += nearbyint(vote * 1e4) / 1e4;
                combien[i]++;
            }
        }
        for (int i = 0; i < n; i++) if (combien[i]) S[i] = total[i] / combien[i];
    }
    vector<int> z;
    for (int i = 0; i < n; i++) if (!isnan(S[i]) && !isnan(futur[i])) z.push_back(i);
    sort(z.begin(), z.end(), [&](int a, int b) { return S[a] < S[b]; });
    double somme = 0, n1 = 0, plus = 0, plus_up = 0;
    for (size_t a = 0; a < z.size();) {
        size_t b = a;
        double k1 = 0;
        for (; b < z.size() && S[z[b]] == S[z[a]]; b++) {
            k1 += up[z[b]];
            if (S[z[b]] > SEUIL) { plus++; plus_up += up[z[b]]; }
        }
        somme += k1 * (a + (b - a + 1) / 2.0);
        n1 += k1;
        a = b;
    }
    double n0 = z.size() - n1;
    return {(n1 && n0) ? (somme - n1 * (n1 + 1) / 2) / (n1 * n0) : 0.5, plus ? plus_up / plus : 0};
}

int main(int argc, char** argv) {
    int essais = argc > 2 ? atoi(argv[2]) : 2000;
    ifstream f(argv[1]);
    string ligne, mot;
    vector<double> futur;
    while (getline(f, ligne)) {
        istringstream s(ligne);
        vector<string> m;
        while (getline(s, mot, ',')) m.push_back(mot);
        if (m.empty()) continue;
        if (F.empty()) { C = m.size() - 3; F.resize(C); }
        auto val = [](const string& x) { return x.empty() ? NAN : atof(x.c_str()); };
        jour.push_back(atoi(m[0].c_str()));
        futur.push_back(val(m[1]));
        for (int c = 0; c < C; c++) F[c].push_back(val(m[2 + c]));
        if (atoi(m.back().c_str())) semestres.push_back(jour.back());
    }
    n = jour.size();
    ordre.resize(C);
    for (int c = 0; c < C; c++) {
        for (int i = 0; i < n; i++) if (!isnan(F[c][i])) ordre[c].push_back(i);
        stable_sort(ordre[c].begin(), ordre[c].end(), [&](int a, int b) { return F[c][a] < F[c][b]; });
    }
    Resultat vrai = essai(futur);
    vector<int> valides;
    for (int i = 0; i < n; i++) if (!isnan(futur[i])) valides.push_back(i);
    int m = valides.size(), marge = 365;
    essais = min(essais, m - 2 * marge);
    vector<double> faux;
    int battu_auc = 0, battu_fav = 0;
    for (int e = 0; e < essais; e++) {
        int d = marge + (long long)e * (m - 2 * marge) / essais;
        vector<double> g = futur;
        for (int j = 0; j < m; j++) g[valides[j]] = futur[valides[(j + d) % m]];
        Resultat r = essai(g);
        faux.push_back(r.auc);
        battu_auc += r.auc >= vrai.auc;
        battu_fav += r.favorable >= vrai.favorable;
    }
    sort(faux.begin(), faux.end());
    auto q = [&](double p) { return faux[(size_t)(p * (faux.size() - 1))]; };
    printf("{\"essais\":%d,\"auc\":%.4f,\"favorable\":%.4f,\"faux_median\":%.4f,\"faux_95\":%.4f,\"faux_max\":%.4f,\"p_auc\":%.4f,\"p_favorable\":%.4f}\n",
           essais, vrai.auc, vrai.favorable, q(0.5), q(0.95), q(1), (1.0 + battu_auc) / (1 + essais), (1.0 + battu_fav) / (1 + essais));
}
