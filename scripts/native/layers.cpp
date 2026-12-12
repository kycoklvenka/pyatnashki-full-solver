// Fast candidate generator for --full. Prices in this process only rank
// heuristics. The caller evaluates, replays and saves every accepted solution.
#include <algorithm>
#include <array>
#include <chrono>
#include <cmath>
#include <cstdint>
#include <functional>
#include <iostream>
#include <limits>
#include <queue>
#include <random>
#include <string>
#include <tuple>
#include <vector>

using namespace std;
using Clock = chrono::steady_clock;
using Path = vector<int>;
constexpr int INF = 1000000000;
constexpr char codes[] = "UDLR";

struct Board {
    int rows, cols, n, weight[2];
    vector<int> row, col;
    vector<array<int,4>> edge;
    Path start;

    Board(int r, int c, int vertical, int horizontal)
        : rows(r), cols(c), n(r*c), weight{vertical,horizontal},
          row(n), col(n), edge(n), start(n) {
        // Each edge is indexed by the direction of the tile, not the hole.
        for(int p=0; p<n; ++p) {
            row[p]=p/c;
            col[p]=p%c;
            edge[p]={row[p]+1<r?p+c:-1, row[p]?p-c:-1,
                     col[p]+1<c?p+1:-1, col[p]?p-1:-1};
        }
    }
    int axis(int x, int y) const { return row[x]==row[y]; }
    int dist(int x,int y) const { return abs(row[x]-row[y])+abs(col[x]-col[y]); }
};

struct Layers {
    const Board &g;
    Path b, pos, parent, dp, queue;
    vector<bool> fixed;
    string route;
    int guide, balance, depth=0;
    Clock::time_point deadline;

    Layers(const Board &board, int guide, int balance, Clock::time_point deadline)
        : g(board), b(g.start), pos(g.n), parent(g.n), dp(g.n), fixed(g.n),
          guide(guide), balance(balance), deadline(deadline) {
        for(int i=0;i<g.n;i++) pos[b[i]]=i;
    }

    void step(int q) {
        int p=pos[0], t=b[q];
        int d=2*g.axis(p,q)+(q<p);
        if(!route.empty() && route.back()==codes[d^1]) route.pop_back();
        else route+=codes[d];
        pos[t]=p; pos[0]=q; b[p]=t; b[q]=0;
    }
    void follow(const Path &path) { for(int i:path) step(i); }

    // Charge for a slide plus the change in estimated work on its tile.
    int loss(int p,int q) const {
        int home=b[q]-1, axis=g.axis(p,q), w=g.weight[axis];
        int x=abs(g.row[home]-g.row[q]), y=abs(g.col[home]-g.col[q]);
        int dx=abs(g.row[home]-g.row[p]), dy=abs(g.col[home]-g.col[p]);
        return w*(10+guide*(dx+dy-x-y)) +
               balance*g.weight[1-axis]*(abs(dx-dy)-abs(x-y));
    }
    int rank(const Path &path) const {
        int p=pos[0], sum=0;
        for(int q:path) {sum+=loss(p,q); p=q;}
        return sum;
    }

    // Monotone only on the longer axis. Each transverse line gets
    // two independent scans from the incoming costs. Recording the
    // entry point instead of a neighbor avoids cyclic backpointers even
    // if some tiles have negative loss. The board is at most 100x100.
    static constexpr int extra=6;
    Path sweep(int target) {
        const int start=pos[0];
        bool vertical=abs(g.row[target]-g.row[start])>=abs(g.col[target]-g.col[start]);
        int gap=vertical?g.row[target]-g.row[start]:g.col[target]-g.col[start];
        int side=vertical?1:g.cols, advance=vertical?g.cols:1;
        if(gap<0) advance=-advance;
        int a=vertical?g.col[start]:g.row[start];
        int c=vertical?g.col[target]:g.row[target];
        int left=max(0,min(a,c)-extra);
        int right=min((vertical?g.cols:g.rows)-1,max(a,c)+extra);
        int score[100];
        for(int i=0;i<=abs(gap);i++) {
            int base=start+i*advance-a*side;
            for(int j=left;j<=right;j++) {
                int cell=base+j*side;
                int value=INF;
                if(!fixed[cell]) {
                    if(!i) { if(j==a) value=0; }
                    else if(dp[cell-advance]!=INF) value=dp[cell-advance]+loss(cell-advance,cell);
                }
                score[j]=value;
            }
            int value=INF,from=-1;
            for(int j=left;j<=right;j++) {
                int v=base+j*side;
                if(value!=INF && !fixed[v] && v!=start) value+=loss(v-side,v);
                else value=INF;
                if(score[j]<=value) {value=score[j];from=j;}
                dp[v]=value;parent[v]=base+from*side;
            }
            value=INF;
            for(int j=right;j>=left;j--) {
                int v=base+j*side;
                if(value!=INF && !fixed[v] && v!=start) value+=loss(v+side,v);
                else value=INF;
                if(score[j]<=value) {value=score[j];from=j;}
                if(value<dp[v]) {dp[v]=value;parent[v]=base+from*side;}
            }
        }
        if(dp[target]==INF) return {};
        Path result;
        for(int cell=target;;cell-=advance) {
            int src=parent[cell];
            while(cell!=src) {result.push_back(cell);cell+=cell<src?side:-side;}
            if(cell==start) break;
            result.push_back(cell);
        }
        reverse(result.begin(),result.end());
        return result;
    }

    Path trace(int goal) {
        Path path;
        for(int q=goal;q!=pos[0];q=parent[q]) path.push_back(q);
        reverse(path.begin(),path.end());
        return path;
    }

    // Evaluate every monotone route in the approach rectangle by a DAG DP.
    // The source tile of an edge is untouched on every path to that edge.
    Path walk(int target) {
        int p=pos[0];
        if(p==target || fixed[target]) return {};
        int dr=g.row[target]-g.row[p], dc=g.col[target]-g.col[p];
        int a=dr>0?g.cols:-g.cols, c=dc>0?1:-1;
        if(abs(dr)+abs(dc)==1) return {target};
        if(abs(dr)+abs(dc)==2) {
            Path best;
            int value=INF;
            auto check=[&](Path trail) {
                for(int u:trail) if(u<0 || fixed[u]) return;
                int v=rank(trail);
                if(v<value) {best=move(trail); value=v;}
            };
            if(dr&&dc) {
                check({p+a,target}); check({p+c,target});
            } else {
                int mid=(p+target)/2;
                if(!fixed[mid]) return {mid,target};
                for(int d: {dr?2:0,dr?3:1})
                    check({g.edge[p][d],g.edge[mid][d],g.edge[target][d],target});
            }
            if(value<INF) return best;
        }
        if(width && abs(dr)+abs(dc)>=5) {
            auto path=sweep(target);
            if(!path.empty()) return path;
        }
        dp[p]=0;
        for(int i=0;i<=abs(dr);i++) for(int j=0;j<=abs(dc);j++) {
            int v=p+i*a+j*c;
            if(v==p) continue;
            dp[v]=INF;
            if(fixed[v]) continue;
            for(int u: {i?v-a:-1,j?v-c:-1}) {
                if(u<0||dp[u]==INF) continue;
                int score=dp[u]+loss(u,v);
                if(score<dp[v]) {dp[v]=score;parent[v]=u;}
            }
        }
        if(dp[target]!=INF) return trace(target);
        // Detour around a blocked corner or the selected tile.
        fill(parent.begin(),parent.end(),-1);
        parent[p]=p;
        queue.clear(); queue.push_back(p);
        for(size_t i=0;i<queue.size();++i) for(int v:g.edge[queue[i]]) {
            if(v<0||fixed[v]||parent[v]!=-1) continue;
            parent[v]=queue[i];
            if(v==target) return trace(target);
            queue.push_back(v);
        }
        return {};
    }

    int future(int p,int goal,int previous,int levels) {
        if(p==goal) return 0;
        int x=abs(g.row[goal]-g.row[p]), y=abs(g.col[goal]-g.col[p]);
        if(!levels) {
            int repeat=max(0,x-y-previous)*g.weight[1]+max(0,y-x-1+previous)*g.weight[0];
            return 20*repeat;
        }
        int best=INF;
        int hole=pos[0];
        fixed[p]=true;
        for(int q:g.edge[p]) {
            if(q<0 || fixed[q] || g.dist(q,goal)>=x+y) continue;
            auto trail=walk(q);
            if(trail.empty() && hole!=q) continue;
            int axis=g.axis(p,q);
            int value=rank(trail)-10*(g.weight[previous]+g.weight[axis]);
            best=min(best,value+simulate(trail,p,q,goal,axis,levels-1));
        }
        fixed[p]=false;
        return best;
    }

    // Only the hole position and the board are consulted during lookahead.
    int simulate(const Path &trail,int p,int q,int goal,int axis,int levels) {
        if(!levels) return future(q,goal,axis,0);
        int hole=pos[0], last=hole;
        for(int v:trail) {swap(b[v],b[last]);last=v;}
        swap(b[last],b[p]);
        pos[0]=p;fixed[p]=false;
        int value=future(q,goal,axis,levels);
        fixed[p]=true;pos[0]=hole;
        swap(b[last],b[p]);
        for(int i=int(trail.size())-1;i>=0;i--) swap(b[trail[i]],b[i?trail[i-1]:hole]);
        return value;
    }

    // Keep a small beam of entire trajectories for ONE selected tile.
    // The rest of the board is shared. Only the current prefix is replayed
    // and reversed during evaluation. No guesses are committed until the
    // whole trajectory reaches the requested tile position.
    static constexpr int radiusLimit=4;
    int width=0, radius=0;
    struct Line {
        Path path;
        int tile, score;
    };
    struct Offer {
        int src, p, q, score, estimate;
        // A straight detour needs at most 2*r+2 steps, a turn 4*r-2.
        int trail[4*radiusLimit], len;
    };
    vector<Line> lines, staging;
    vector<Offer> choices;

    // The blank is at hole. Reach q around p, either along a flank
    // (straight push) or within the quadrant between hole and q (turn).
    // Both families are simple paths so no visited cell is charged twice.
    void detours(int j,int q,int goal) {
        const auto &cur=lines[j];
        int p=cur.tile, hole=cur.path.back();
        int before=g.axis(hole,p), axis=g.axis(p,q);
        int x=abs(g.row[q]-g.row[goal]), y=abs(g.col[q]-g.col[goal]);
        int repeat=max(0,x-y-axis)*g.weight[1]+max(0,y-x-1+axis)*g.weight[0];
        // For a completed monotone trajectory, the sum of axis charges of
        // the pushes is constant. Use the same residual as future().
        int base=cur.score-10*(g.weight[before]+g.weight[axis]);
        Offer a{j,p,q,0,0,{},0};
        auto add=[&]() {
            int prev=hole;
            a.score=base;
            for(int i=0;i<a.len;i++) {
                int v=a.trail[i];
                if(fixed[v]) return;
                a.score+=loss(prev,v);
                prev=v;
            }
            a.estimate=a.score+20*repeat;
            if(!choices.empty() && choices.back().src==j && choices.back().q==q) {
                if(a.score<choices.back().score) choices.back()=a;
            } else choices.push_back(a);
        };
        if(before!=axis) {
            int forward=q-p, back=hole-p;
            int d1=2*axis+(forward<0), d2=2*before+(back<0);
            int h=hole;
            for(int l=1;l<=radius && h>=0;l++,h=g.edge[h][d2]) {
                int v=q;
                for(int r=1;r<=radius && v>=0;r++,v=g.edge[v][d1]) {
                    a.len=0;
                    for(int m=2;m<=l;m++) a.trail[a.len++]=p+m*back;
                    for(int m=1;m<=r;m++) a.trail[a.len++]=h+m*forward;
                    for(int m=l-1;m>=0;m--) a.trail[a.len++]=v+m*back;
                    for(int m=r-1;m>0;m--) a.trail[a.len++]=p+m*forward;
                    add();
                }
            }
        } else {
            for(int d:{axis?0:2,axis?1:3}) {
                int len=0,cell=hole;
                while(len<radius && (cell=g.edge[cell][d])>=0) ++len;
                int delta=g.edge[hole][d]-hole;
                for(int l=1;l<=len;l++) for(int r=1;r<=len;r++) {
                    a.len=0;
                    for(int m=1;m<=l;m++) a.trail[a.len++]=hole+m*delta;
                    for(int m=l;m!=r;m+=l<r?1:-1) a.trail[a.len++]=p+m*delta;
                    a.trail[a.len++]=p+r*delta;
                    for(int m=r;m>=0;m--) a.trail[a.len++]=q+m*delta;
                    add();
                }
            }
        }
    }

    bool plan(int t,int goal) {
        int origin=pos[t], z=pos[0], rem=g.dist(origin,goal);
        if(!rem) return true;
        lines.resize(width);
        staging.resize(width);
        fixed[origin]=true;
        int n=0;
        for(int q:g.edge[origin]) {
            if(q<0 || fixed[q] || g.dist(q,goal)>=rem) continue;
            auto path=walk(q);
            if(path.empty() && q!=z) continue;
            int cost=rank(path)-10*g.weight[g.axis(origin,q)];
            path.push_back(origin);
            lines[n++]={move(path),q,cost};
        }
        fixed[origin]=false;
        for(int k=1;k<rem && n;k++) {
            choices.clear();
            for(int j=0;j<n;j++) {
                const auto &cur=lines[j];
                int last=z;
                for(int v:cur.path) {swap(b[last],b[v]);last=v;}
                for(int q:g.edge[cur.tile])
                    if(q>=0 && !fixed[q] && g.dist(q,goal)<rem-k) detours(j,q,goal);
                for(int i=int(cur.path.size())-1;i>=0;i--)
                    swap(b[cur.path[i]],b[i?cur.path[i-1]:z]);
            }
            sort(choices.begin(),choices.end(),[](const Offer &a,const Offer &b){
                return a.estimate<b.estimate;
            });
            n=0;
            for(const auto &a:choices) {
                // Approximate dominance: same new tile and hole positions.
                // The collateral tiles may differ, so this is not exact.
                bool skip=false;
                for(int j=0;j<n;j++)
                    if(staging[j].tile==a.q && staging[j].path.back()==a.p) skip=true;
                if(skip) continue;
                auto &u=staging[n++];
                u.tile=a.q;u.score=a.score;
                u.path=lines[a.src].path;
                u.path.insert(u.path.end(),a.trail,a.trail+a.len);
                u.path.push_back(a.p);
                if(n==width) break;
            }
            lines.swap(staging);
        }
        if(!n) return false;
        int best=0;
        for(int i=1;i<n;i++) if(lines[i].score<lines[best].score) best=i;
        follow(lines[best].path);
        return true;
    }

    bool put(int t,int goal) {
        if(width && plan(t,goal)) return true;
        // A turn costs two blank steps, a repeated push needs two more
        // perpendicular steps. Reserve for repeats still forced after q.
        while(pos[t]!=goal) {
            int p=pos[t], rem=g.dist(p,goal);
            fixed[p]=true;
            Path chosen;
            int best=INF;
            for(int q:g.edge[p]) {
                if(q<0||fixed[q]||g.dist(q,goal)>=rem) continue;
                auto trail=walk(q);
                if(trail.empty() && pos[0]!=q) continue;
                int axis=g.axis(p,q);
                int horizon=(g.row[p]==g.row[goal] || g.col[p]==g.col[goal])?0:depth;
                int value=rank(trail)-10*g.weight[axis]+simulate(trail,p,q,goal,axis,horizon);
                if(value<best) {best=value;chosen=move(trail);}
            }
            fixed[p]=false;
            if(best==INF) return false;
            follow(chosen); step(p);
        }
        return true;
    }

    // Finish a pair or the final 2x2 by projecting onto two labels and
    // the blank. The third tile of a 2x2 is then fixed by the endpoint.
    bool small(const Path &cells, int t, int u, bool last) {
        auto id=[&](int p){return int(find(cells.begin(),cells.end(),p)-cells.begin());};
        int n=cells.size(), z=id(pos[0]), x=id(pos[t]), y=id(pos[u]);
        if(z==n||x==n||y==n) return false;
        int root=z*36+x*6+y;
        int dist[216], prev[216];
        fill(dist,dist+216,INF);dist[root]=0;
        using Item=pair<int,int>;
        priority_queue<Item,vector<Item>,greater<Item>> todo;
        todo.emplace(0,root);
        while(!todo.empty()) {
            auto [cost,s]=todo.top();todo.pop();
            if(dist[s]!=cost) continue;
            int p=s/36,a=s/6%6,c=s%6;
            if(a==0&&c==1&&(!last||p==3)) {
                Path trail;
                for(int j=s;j!=root;j=prev[j]) trail.push_back(cells[j/36]);
                reverse(trail.begin(),trail.end());follow(trail);
                return true;
            }
            for(int q:g.edge[cells[p]]) {
                int v=id(q);
                if(v==n) continue;
                int ns=v*36+(v==a?p:a)*6+(v==c?p:c);
                int price=cost+g.weight[g.axis(cells[p],q)];
                if(price<dist[ns]) {
                    prev[ns]=s;dist[ns]=price;todo.emplace(price,ns);
                }
            }
        }
        return false;
    }

    bool border(bool horizontal,int top,int left,int policy) {
        int first=top*g.cols+left;
        int side=horizontal?1:g.cols, down=horizontal?g.cols:1;
        int last=first+side*((horizontal?g.cols-left:g.rows-top)-1);
        while(last-first>side) {
            if(Clock::now()>=deadline) return false;
            bool back=policy==1;
            if(policy==2) {
                auto quality=[&](int p){
                    int q=pos[p+1];
                    return p==q?-1:g.dist(pos[0],q)+g.dist(q,p);
                };
                back=quality(last)<quality(first);
            }
            int target=back?last:first;
            if(!put(target+1,target)) return false;
            fixed[target]=true;
            if(back) last-=side;else first+=side;
        }
        int a=first+1,c=last+1;
        Path strip{first,last,first+down,last+down,first+2*down,last+2*down};
        if(pos[a]!=first||pos[c]!=last) {
            if(!small(strip,a,c,false)) {
                if(!put(a,last)) return false;
                fixed[last]=true;
                if(pos[c]==first || (pos[0]==first && pos[c]==first+down)) {
                    if(find(strip.begin(),strip.end(),pos[0])==strip.end()) {
                        fixed[first]=true;
                        auto entry=walk(first+down);
                        fixed[first]=false;
                        if(entry.empty()) return false;
                        follow(entry);
                    }
                } else if(!put(c,last+down)) return false;
                if(find(strip.begin(),strip.end(),pos[0])==strip.end()) {
                    int other=pos[c];
                    fixed[other]=true;
                    auto entry=walk(first+down);
                    fixed[other]=false;
                    if(entry.empty()) return false;
                    follow(entry);
                }
                fixed[last]=false;
                if(!small(strip,a,c,false)) return false;
            }
        }
        fixed[first]=fixed[last]=true;
        return true;
    }

    bool solve(int policy, double ratio) {
        int r=0,c=0;
        while(g.rows-r>2 || g.cols-c>2) {
            if(Clock::now()>=deadline) return false;
            bool horizontal=g.cols-c==2 || (g.rows-r>2 && g.rows-r>ratio*(g.cols-c));
            if(!border(horizontal,r,c,policy)) return false;
            if(horizontal) r++;else c++;
        }
        int p=r*g.cols+c;
        return small({p,p+1,p+g.cols,p+g.cols+1},p+1,p+2,true);
    }
};

// Beam for a walk from the goal or a small dense puzzle. Penalize the
// number of misplaced tiles cut off from the hole by restored cells.
struct Node {
    vector<uint16_t> b;
    string route;
    int hole=0, previous=-1, wrong=0;
    int64_t h=0, paid=0;
    uint64_t hash=0;
};
struct Transition {
    int64_t merit, h, paid;
    uint64_t hash;
    int source, direction, wrong;
};

struct Search {
    Board &g;
    Clock::time_point deadline;
    string best;
    int64_t cost=numeric_limits<int64_t>::max();

    void consider(const string &route) {
        int64_t score=0;
        for(char d:route) score+=g.weight[d=='L'||d=='R'];
        if(score<cost || (score==cost && route.size()<best.size())) {
            best=route;cost=score;
        }
    }

    void layers(int depth, int guide, int balance, int side, double ratio,
                const string &prefix="",int width=0,int radius=0) {
        Layers s(g,guide,balance,deadline);
        s.depth=depth;
        s.width=width;
        s.radius=radius;
        if(s.solve(side,ratio)) {
            consider(prefix+s.route);
        }
    }

    void beam(int width,int separation,int finish,int seed,Clock::time_point stop,bool local=false) {
        vector<Node> current(width), next(width);
        auto &root=current[0];
        root.b.assign(g.start.begin(),g.start.end());
        mt19937_64 random(seed);
        vector<uint64_t> mix(g.n);
        vector<uint64_t> history(1<<17);
        int distance=0;
        for(int p=0;p<g.n;++p) {
            mix[p]=random();
            int t=g.start[p];
            root.wrong+=(t!=p+1);
            if(!t) root.hole=p;
            else {
                distance+=g.dist(t-1,p);
                root.h+=abs(g.row[t-1]-g.row[p])*g.weight[0]+abs(g.col[t-1]-g.col[p])*g.weight[1];
            }
        }
        int unit=(g.weight[0]+g.weight[1])/2;
        int n=1, stale=0, mark=0;
        Path seen(g.n), work(g.n);
        vector<Transition> choices;
        choices.reserve(4*width);
        int64_t low=3*root.h;
        Node prefix;
        // The beam and its lossy hash history are only candidate generators.
        // Never use them for a proof. Limit both route storage and stagnation.
        int maxSteps=min(6000,5*distance+80);
        for(int k=0;k<maxSteps && stale<(separation?640:100);k++) {
            choices.clear();
            for(int j=0;j<n;j++) {
                if(j%32==0 && Clock::now()>=stop) return;
                auto &state=current[j];
                int p=state.hole;
                for(int d=0;d<4;d++) {
                    int q=g.edge[p][d];
                    if(q<0 || q==state.previous) continue;
                    int l=state.b[q]-1;
                    uint64_t hash=state.hash^(mix[l]*(mix[q]^mix[p]));
                    auto &key=history[hash&(history.size()-1)];
                    if(key==hash) continue;
                    key=hash;
                    int wrong=state.wrong+(l==q)-(l==p);
                    int isolated=0;
                    if(separation) {
                        state.b[p]=l+1;
                        int tail=1; work[0]=q; seen[q]=++mark;
                        for(int i=0;i<tail;i++) for(int v:g.edge[work[i]]) {
                            if(v>=0 && seen[v]!=mark && state.b[v]!=v+1) {
                                work[tail++]=v; seen[v]=mark;
                            }
                        }
                        isolated=wrong-tail;
                        state.b[p]=0;
                    }
                    int price=g.weight[d/2];
                    int64_t h=state.h+(g.dist(l,p)-g.dist(l,q))*price;
                    int64_t paid=state.paid+price;
                    if(local && paid+h>=cost) continue;
                    int64_t merit=100*h+int64_t(unit)*(separation*isolated+finish*wrong)
                                 + (g.weight[0]==g.weight[1]?0:25*paid);
                    if(wrong==1) {
                        consider(state.route+codes[d]);
                        return;
                    }
                    choices.push_back({merit,h,paid,hash,j,d,wrong});
                }
            }
            n=min(width,int(choices.size()));
            if(!n) break;
            auto less=[](const Transition &a,const Transition &b){
                return tie(a.merit,a.hash)<tie(b.merit,b.hash);
            };
            if(n<int(choices.size()))
                nth_element(choices.begin(),choices.begin()+n,choices.end(),less);
            stale++;
            for(int j=0;j<n;j++) {
                auto &c=choices[j];
                const auto &s=current[c.source];
                auto &u=next[j];
                int p=s.hole, q=g.edge[p][c.direction];
                u.b=s.b; u.b[p]=u.b[q]; u.b[q]=0;
                u.previous=p; u.hole=q; u.h=c.h; u.paid=c.paid;
                u.wrong=c.wrong; u.hash=c.hash;
                u.route=s.route; u.route+=codes[c.direction];
                if(3*c.h+c.paid<low) {
                    low=3*c.h+c.paid;
                    stale=0;
                    prefix=u;
                }
            }
            current.swap(next);
        }
        if(!local && !prefix.route.empty() && Clock::now()<stop) {
            auto original=g.start;
            g.start.assign(prefix.b.begin(),prefix.b.end());
            layers(1,10,5,2,1.0,prefix.route);
            g.start.swap(original);
        }
    }

    // Solve short, overlapping portions of the current route as independent
    // subproblems. The goal hole may be anywhere inside the visited box.
    // Label each other tile by its endpoint index+1 and undo the old moves
    // to obtain the exact starting permutation without copying a big board.
    void improve(unsigned seed,Clock::time_point stop) {
        mt19937 rng(seed);
        int start=find(g.start.begin(),g.start.end(),0)-g.start.begin();
        auto direction=[](char code){return int(find(codes,codes+4,code)-codes);};
        while(Clock::now()<stop && best.size()>=24) {
            int length=min(int(best.size()),40+int(rng()%151));
            int left=rng()%(best.size()-length+1);
            int right=left+length;
            int z=start;
            for(int i=0;i<left;i++) z=g.edge[z][direction(best[i])];
            int x=g.row[z], y=g.col[z], a=x,b=y;
            int limit=0;
            for(int i=left;i<right;i++) {
                int d=direction(best[i]);
                z=g.edge[z][d];
                x=min(x,g.row[z]); y=min(y,g.col[z]);
                a=max(a,g.row[z]); b=max(b,g.col[z]);
                limit+=g.weight[d/2];
            }
            Board box(a-x+1,b-y+1,g.weight[0],g.weight[1]);
            for(int i=0;i<box.n;i++) box.start[i]=i+1;
            int hole=(g.row[z]-x)*box.cols+g.col[z]-y;
            box.start[hole]=0;
            for(int i=right-1;i>=left;--i) {
                int q=box.edge[hole][direction(best[i])^1];
                swap(box.start[hole],box.start[q]);
                hole=q;
            }
            int h=0;
            for(int i=0;i<box.n;i++) if(int t=box.start[i])
                h+=abs(box.row[t-1]-box.row[i])*box.weight[0]+abs(box.col[t-1]-box.col[i])*box.weight[1];
            if(h==limit) continue;
            Search s{box,stop,{}};
            s.cost=limit;
            if(h) {
                unsigned localSeed=rng();
                int finish=rng()%3*15, separation=rng()%3*240, width=64+(rng()%3)*96;
                s.beam(width,separation,finish,localSeed,stop,true);
            } else s.cost=0;
            if(s.cost<limit) {
                best.replace(left,length,s.best);
                cost+=s.cost-limit;
            }
        }
    }

    void run(unsigned seed) {
        int misplaced=0, distance=0;
        for(int i=0;i<g.n;i++) if(g.start[i] && g.start[i]!=i+1) {
            misplaced++;
            distance+=g.dist(i,g.start[i]-1);
        }
        bool sparse=misplaced<1200 && distance<1800 && misplaced*3<g.n;
        bool useBeam=sparse || (g.n<=256 && distance<1600 && min(g.rows,g.cols)>2);
        // Keep a fast first answer, then spend time on deeper rollouts.
        layers(0,12,5,2,1.);
        if(useBeam) {
            // On dense small boards a full-board beam may spend the
            // budget refining a weak prefix. Supply a few complete tile
            // trajectories as alternative starting routes for repair.
            if(!sparse) {
                for(int side:{2,0,1}) for(int radius:{2,3,4}) {
                    if(Clock::now()>=deadline) return;
                    layers(0,11,5,side,1.,"",8,radius);
                }
            }
            int widths[]={256,128,512,96,384,768,1024,192};
            int penalty[]={600,1000,500,700,400,900,300,1200};
            auto now=Clock::now();
            auto stop=now+(deadline-now)*(sparse?6:5)/10;
            for(int i=0;i<60 && Clock::now()<stop;i++) {
                unsigned k=i+seed;
                int width=widths[k%8];
                if(!sparse) width*=2;
                beam(width,sparse?penalty[k%8]:0,i<2?0:int(k%4)*15,seed+i/2,stop);
            }
            if(best.size()>=24 && best.size()<=6000) improve(seed+111,deadline);
        } else {
            // Complete a modest beam first, then vary trajectory width,
            // detour radius and the relative penalties for collateral moves.
            // With a nearly free long axis, a transverse move can
            // dominate a whole row of progress. Try weaker distance
            // guidance before the general portfolio.
            if((3*g.rows<g.cols && g.weight[0]>5*g.weight[1]) ||
               (3*g.cols<g.rows && g.weight[1]>5*g.weight[0])) {
                layers(0,2,6,2,1.,"",5,4);
                layers(0,3,7,2,1.,"",5,2);
            }
            mt19937 rng(seed);
            for(int i=0;i<80 && Clock::now()<deadline;i++) {
                int side=i<2?2:rng()%3;
                int guide=i<2?11:8+rng()%6;
                int balance=i<2?5:3+rng()%4;
                int radius=i==0?2:i==1?4:2+rng()%3;
                int width=i==0?6:i==1?8:6+rng()%11;
                double ratio=i<2?1.:0.78+0.005*(rng()%90);
                if(seed && i<2) {
                    guide=9+rng()%4;
                    balance=3+rng()%4;
                    if(i==0) radius=3;
                }
                layers(0,guide,balance,side,ratio,"",width,radius);
            }
        }
        mt19937 random(seed);
        for(int i=0;i<120 && Clock::now()<deadline;i++) {
            int depth=i<3?2+2*i:int(2+random()%6);
            int side=i<3?(i+seed)%3:random()%3;
            int guide=i<3?12:8+random()%10;
            int balance=i<3?5:2+random()%8;
            double ratio=i<3?1.:0.73+0.006*(random()%100);
            layers(depth,guide,balance,side,ratio);
        }
    }
};

int main() {
    int r,c,v,h;
    unsigned seed;
    double seconds;
    if(!(cin>>r>>c>>v>>h>>seed>>seconds) || min(r,c)<2 || max(r,c)>100
       || min(v,h)<1 || max(v,h)>100 || !(seconds>=0 && seconds<=1200)) return 2;
    Board g(r,c,v,h);
    vector<bool> seen(g.n);
    for(int &t:g.start) {
        if(!(cin>>t) || t<0 || t>=g.n || seen[t]) return 2;
        seen[t]=true;
    }
    auto end=Clock::now()+chrono::duration_cast<Clock::duration>(chrono::duration<double>(seconds));
    Search search{g,end,{}};
    search.run(seed);
    cout<<search.best<<'\n';
    return 0;
}
