"""Check individual C++ search primitives even when another worker would win."""

from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]
from pyatnashki.checkpoint import directions_to_order
from pyatnashki.problem import replay
from test_large_full import permuted

COMPILER = shutil.which("c++") or shutil.which("g++") or shutil.which("clang++")

# Run the primitives directly without the time-limited portfolio, Python
# fallback, or a dependence on any particular ordering of equal scores.
DRIVER = r"""
#define main unused_solver_entry
#include "layers.cpp"
#undef main

int main(int argc, char **argv) {
    int r,c;
    cin>>r>>c;
    Board g(r,c,19,100);
    for(auto &t:g.start) cin>>t;
    Layers s(g,11,5,Clock::time_point::max());
    if(string(argv[1])=="plan") {
        s.width=6;
        s.radius=Layers::radiusLimit;
        if(!s.solve(2,1.)) return 1;
        cout<<s.route;
    } else if(string(argv[1])=="walk") {
        int hole=s.pos[0];
        for(int target=0;target<g.n;target++) if(target!=hole) {
            // Exhaust every simple path monotone on the selected axis.
            bool vertical=abs(g.row[target]-g.row[hole])>=abs(g.col[target]-g.col[hole]);
            const auto &axis=vertical?g.row:g.col;
            int sign=axis[target]>axis[hole]?1:-1;
            int expected=INF;
            vector<bool> seen(g.n);
            function<void(int,int)> visit=[&](int p,int score) {
                if(p==target) {expected=min(expected,score);return;}
                seen[p]=true;
                for(int q:g.edge[p])
                    if(q>=0 && !seen[q] && (axis[q]-axis[p])*sign>=0 &&
                       (axis[target]-axis[q])*sign>=0)
                        visit(q,score+s.loss(p,q));
                seen[p]=false;
            };
            visit(hole,0);
            auto path=s.sweep(target);
            int p=hole;
            seen[hole]=true;
            for(int q:path) {
                if(q<0 || q>=g.n || seen[q] || g.dist(p,q)!=1) return 2;
                seen[q]=true;
                p=q;
            }
            if(p!=target || s.rank(path)!=expected) return 3;
        }
    } else {
        // The hole is not in the bottom-right corner at the end of this
        // repeated loop. Replacing it must leave the entire suffix legal.
        auto end=Clock::now()+chrono::milliseconds(100);
        Search local{g,end,{}};
        string input;
        cin>>input;
        local.consider(input);
        local.improve(111,end);
        cout<<local.best;
    }
}
"""


@unittest.skipUnless(COMPILER, "C++17 compiler unavailable")
class FrontierTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        cls.exe = Path(temp.name) / "driver"
        subprocess.run([COMPILER, "-std=c++17", "-O2", "-I", str(ROOT / "scripts/native"),
                        "-x", "c++", "-", "-o", str(cls.exe)], check=True,
                       input=DRIVER, text=True, timeout=60)

    def invoke(self, mode, puzzle, route=""):
        data = " ".join(map(str, (puzzle.rows, puzzle.cols, *puzzle.board, route)))
        return subprocess.check_output([str(self.exe), mode], input=data, text=True, timeout=20)

    def test_sweep_against_enumeration(self):
        for seed in range(12):
            self.invoke("walk", permuted(4, 4, (1, 1, 1, 1), seed))

    def test_beam_detours_on_borders(self):
        for r, c in ((2, 55), (68, 2), (3, 21), (33, 5), (21, 21), (30, 45)):
            puzzle = permuted(r, c, (2**80, 3, 0, 0), 36214+r)
            route = self.invoke("plan", puzzle)
            result = replay(puzzle, directions_to_order(puzzle, route))
            self.assertEqual(result.board, (*range(1, r*c), 0))

    def test_repair_keeps_intermediate_layout(self):
        from pyatnashki.problem import Puzzle
        puzzle = Puzzle(3, 4, (1, 2, 3, 4, 5, 0, 6, 7, 9, 10, 11, 8))
        route = "UD" * 25 + "LLU"
        repaired = self.invoke("repair", puzzle, route)
        self.assertLess(len(repaired), len(route))
        for codes in (route, repaired):
            result = replay(puzzle, directions_to_order(puzzle, codes))
            self.assertEqual(result.placed, 11)
