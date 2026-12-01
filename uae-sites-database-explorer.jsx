import { useState, useMemo } from "react";

const SITES = [
  {id:"UAE-001",lat:25.0,lng:56.2,cat:0,name:"Wadi Al Helo Main Settlement",emirate:"Sharjah",period:"Neolithic–Islamic",acc:"exact"},
  {id:"UAE-002",lat:25.0,lng:56.2,cat:4,name:"Wadi Al Helo Islamic Watchtower",emirate:"Sharjah",period:"Islamic",acc:"exact"},
  {id:"UAE-003",lat:25.0,lng:56.2,cat:3,name:"Wadi Al Helo Umm An Nar Tomb",emirate:"Sharjah",period:"Bronze Age",acc:"exact"},
  {id:"UAE-004",lat:25.0,lng:56.2,cat:0,name:"Wadi Al Helo Upper Settlement",emirate:"Sharjah",period:"19th century",acc:"high"},
  {id:"UAE-005",lat:25.0,lng:56.2,cat:5,name:"Wadi Al Helo Petroglyphs 0-4",emirate:"Sharjah",period:"Neolithic–Bronze Age",acc:"high"},
  {id:"UAE-006",lat:25.0,lng:56.2,cat:5,name:"Wadi Al Helo Lower Glyphs",emirate:"Sharjah",period:"Neolithic",acc:"moderate"},
  {id:"UAE-007",lat:25.0,lng:56.2,cat:1,name:"Wadi Al Helo Agri Terraces",emirate:"Sharjah",period:"Iron Age–Islamic",acc:"moderate"},
  {id:"UAE-008",lat:25.0,lng:56.2,cat:0,name:"Eisa Al Thabbahi Farmhouse",emirate:"Sharjah",period:"19th century",acc:"high"},
  {id:"UAE-009",lat:25.0,lng:56.2,cat:4,name:"Wadi Al Helo 2nd Watchtower",emirate:"Sharjah",period:"Islamic",acc:"moderate"},
  {id:"UAE-010",lat:25.0,lng:56.2,cat:4,name:"Wadi Al Helo 3rd Watchtower",emirate:"Sharjah",period:"Islamic",acc:"moderate"},
  {id:"UAE-011",lat:25.0,lng:56.2,cat:3,name:"Wadi Helo Pre-Islamic Burials",emirate:"Sharjah",period:"Pre-Islamic",acc:"moderate"},
  {id:"UAE-012",lat:25.4,lng:56.2,cat:3,name:"Shimal Burial Cairn Complex",emirate:"RAK",period:"Umm An Nar/Wadi Suq",acc:"high"},
  {id:"UAE-013",lat:25.3,lng:56.2,cat:0,name:"Shimal Settlement Complex",emirate:"RAK",period:"Bronze Age",acc:"high"},
  {id:"UAE-014",lat:25.4,lng:56.2,cat:4,name:"Shimal Fort (Sheba's Palace)",emirate:"RAK",period:"Pre-Islamic–Islamic",acc:"high"},
  {id:"UAE-015",lat:25.4,lng:56.2,cat:3,name:"Shimal Umm An Nar Tombs N",emirate:"RAK",period:"Umm An Nar",acc:"moderate"},
  {id:"UAE-016",lat:25.4,lng:56.0,cat:4,name:"Dhayah Fort (Hilltop)",emirate:"RAK",period:"Bronze Age–19th c",acc:"high"},
  {id:"UAE-017",lat:25.4,lng:56.0,cat:0,name:"Dhayah Lower Fort & Settlement",emirate:"RAK",period:"Wadi Suq–Islamic",acc:"high"},
  {id:"UAE-018",lat:25.4,lng:56.0,cat:4,name:"Dhayah Palm Watchtowers",emirate:"RAK",period:"Islamic",acc:"moderate"},
  {id:"UAE-019",lat:25.4,lng:56.0,cat:1,name:"Dhayah Terraced Agriculture",emirate:"RAK",period:"Islamic",acc:"moderate"},
  {id:"UAE-020",lat:25.4,lng:56.0,cat:0,name:"Julfar (Al Mataf)",emirate:"RAK",period:"14th–17th c",acc:"high"},
  {id:"UAE-021",lat:25.4,lng:56.0,cat:0,name:"Julfar (Al Nudud)",emirate:"RAK",period:"13th–16th c",acc:"high"},
  {id:"UAE-022",lat:25.4,lng:56.0,cat:0,name:"Kush Archaeological Tell",emirate:"RAK",period:"Sasanian–Islamic",acc:"high"},
  {id:"UAE-023",lat:25.4,lng:56.0,cat:4,name:"Wadi Sur Wall (7km)",emirate:"RAK",period:"Islamic",acc:"moderate"},
  {id:"UAE-024",lat:25.4,lng:56.0,cat:0,name:"Rams Pearl Diving Village",emirate:"RAK",period:"Islamic–19th c",acc:"moderate"},
  {id:"UAE-025",lat:25.3,lng:56.0,cat:0,name:"Khatt Archaeological Area",emirate:"RAK",period:"5000 years",acc:"moderate"},
  {id:"UAE-026",lat:25.3,lng:56.0,cat:2,name:"Khatt Falaj / Springs",emirate:"RAK",period:"Iron Age–Islamic",acc:"moderate"},
  {id:"UAE-027",lat:25.4,lng:56.1,cat:3,name:"Seih Al Harf Wadi Suq Tombs",emirate:"RAK",period:"Wadi Suq",acc:"moderate"},
  {id:"UAE-028",lat:25.7,lng:56.0,cat:0,name:"Al Jazirah Al Hamra",emirate:"RAK",period:"18th–20th c",acc:"high"},
  {id:"UAE-029",lat:25.0,lng:56.0,cat:0,name:"Hatta Heritage Village",emirate:"Dubai",period:"Multi-period",acc:"high"},
  {id:"UAE-030",lat:24.8,lng:56.1,cat:3,name:"Hatta Bronze Age Tombs",emirate:"Dubai",period:"Bronze Age",acc:"moderate"},
  {id:"UAE-031",lat:25.0,lng:56.0,cat:4,name:"Hatta Fort & Watchtowers",emirate:"Dubai",period:"Islamic",acc:"high"},
  {id:"UAE-032",lat:25.0,lng:56.1,cat:2,name:"Hatta Falaj System",emirate:"Dubai",period:"Iron Age–Islamic",acc:"moderate"},
  {id:"UAE-033",lat:25.3,lng:56.2,cat:2,name:"Masafi Falaj System",emirate:"Fujairah",period:"Iron Age–Islamic",acc:"moderate"},
  {id:"UAE-034",lat:25.3,lng:56.2,cat:4,name:"Masafi Fort",emirate:"Fujairah",period:"19th c",acc:"high"},
  {id:"UAE-035",lat:25.3,lng:56.2,cat:0,name:"Masafi Iron Age Settlement",emirate:"Fujairah",period:"Iron Age",acc:"moderate"},
  {id:"UAE-036",lat:25.2,lng:56.2,cat:0,name:"Bithnah Settlement",emirate:"Fujairah",period:"Multi-period",acc:"high"},
  {id:"UAE-037",lat:25.2,lng:56.2,cat:3,name:"Bithnah Long Tomb",emirate:"Fujairah",period:"Wadi Suq–Iron Age",acc:"high"},
  {id:"UAE-038",lat:25.2,lng:56.2,cat:3,name:"Bithnah Wadi Suq Tombs",emirate:"Fujairah",period:"Wadi Suq",acc:"moderate"},
  {id:"UAE-039",lat:25.1,lng:56.3,cat:4,name:"Fujairah Fort",emirate:"Fujairah",period:"16th c",acc:"high"},
  {id:"UAE-040",lat:25.4,lng:56.4,cat:0,name:"Al Bidya Mosque & Settlement",emirate:"Fujairah",period:"15th c",acc:"high"},
  {id:"UAE-041",lat:25.4,lng:56.4,cat:4,name:"Al Bidya Watchtowers",emirate:"Fujairah",period:"15th c",acc:"high"},
  {id:"UAE-042",lat:25.4,lng:56.4,cat:3,name:"Al Bidya Portuguese Fort",emirate:"Fujairah",period:"16th c Portuguese",acc:"moderate"},
  {id:"UAE-043",lat:25.1,lng:56.3,cat:0,name:"Qidfa Iron Age Site",emirate:"Fujairah",period:"Iron Age",acc:"moderate"},
  {id:"UAE-044",lat:25.1,lng:56.3,cat:3,name:"Qidfa Collective Tomb",emirate:"Fujairah",period:"Iron Age",acc:"moderate"},
  {id:"UAE-045",lat:25.6,lng:56.3,cat:0,name:"Dibba Al-Fujairah Old Town",emirate:"Fujairah",period:"Islamic",acc:"moderate"},
  {id:"UAE-046",lat:25.6,lng:56.2,cat:3,name:"Dibba Foothills Cairns",emirate:"Fujairah",period:"Bronze Age",acc:"moderate"},
  {id:"UAE-047",lat:25.1,lng:56.3,cat:0,name:"Kalba Old Settlement",emirate:"Sharjah",period:"Islamic",acc:"moderate"},
  {id:"UAE-048",lat:25.1,lng:56.4,cat:4,name:"Kalba Fort",emirate:"Sharjah",period:"Islamic",acc:"high"},
  {id:"UAE-049",lat:25.0,lng:56.4,cat:0,name:"Khor Fakkan Settlement",emirate:"Sharjah",period:"Islamic",acc:"moderate"},
  {id:"UAE-050",lat:25.0,lng:56.3,cat:4,name:"Khor Fakkan Fort Remains",emirate:"Sharjah",period:"Portuguese/Islamic",acc:"moderate"},
  {id:"UAE-051",lat:25.1,lng:56.1,cat:1,name:"Wadi Shaam Terraces",emirate:"RAK",period:"Pre-modern",acc:"moderate"},
  {id:"UAE-052",lat:25.1,lng:56.1,cat:0,name:"Wadi Shaam Ridge Settlement",emirate:"RAK",period:"Unknown",acc:"moderate"},
  {id:"UAE-053",lat:25.1,lng:56.1,cat:0,name:"Khabb Shamsi Ruins",emirate:"RAK",period:"Islamic–19th c",acc:"moderate"},
  {id:"UAE-054",lat:25.1,lng:56.1,cat:4,name:"Awhala Fort",emirate:"Sharjah",period:"Islamic",acc:"moderate"},
  {id:"UAE-055",lat:25.1,lng:56.1,cat:0,name:"Awhala Village Ruins",emirate:"Sharjah",period:"Islamic",acc:"moderate"},
  {id:"UAE-056",lat:25.1,lng:55.9,cat:0,name:"Mleiha Archaeological Site",emirate:"Sharjah",period:"Pre-Islamic",acc:"high"},
  {id:"UAE-057",lat:25.1,lng:55.9,cat:3,name:"Mleiha Tombs",emirate:"Sharjah",period:"Pre-Islamic",acc:"high"},
  {id:"UAE-058",lat:25.2,lng:55.8,cat:4,name:"Mleiha Lookout Tower",emirate:"Sharjah",period:"Pre-Islamic",acc:"high"},
  {id:"UAE-059",lat:25.1,lng:55.8,cat:3,name:"Jebel Al-Buhais Necropolis",emirate:"Sharjah",period:"8000+ years",acc:"high"},
  {id:"UAE-060",lat:25.1,lng:55.8,cat:0,name:"Jebel Faya (UNESCO 2024)",emirate:"Sharjah",period:"200,000+ years",acc:"high"},
  {id:"UAE-061",lat:25.1,lng:55.9,cat:0,name:"Muwailih Iron Age",emirate:"Sharjah",period:"Iron Age",acc:"high"},
  {id:"UAE-062",lat:24.2,lng:55.8,cat:3,name:"Jebel Hafeet Tombs (UNESCO)",emirate:"Abu Dhabi",period:"3200-2600 BCE",acc:"high"},
  {id:"UAE-063",lat:24.1,lng:55.7,cat:0,name:"Hili Archaeological Park (UNESCO)",emirate:"Abu Dhabi",period:"Umm An Nar/Iron Age",acc:"high"},
  {id:"UAE-064",lat:24.2,lng:55.7,cat:2,name:"Bidaa Bint Saud Falaj (UNESCO)",emirate:"Abu Dhabi",period:"Iron Age",acc:"high"},
  {id:"UAE-065",lat:24.2,lng:55.8,cat:4,name:"Al Jahili Fort",emirate:"Abu Dhabi",period:"19th c",acc:"high"},
  {id:"UAE-066",lat:24.2,lng:55.8,cat:0,name:"Rumailah Iron Age",emirate:"Abu Dhabi",period:"Iron Age",acc:"moderate"},
  {id:"UAE-067",lat:25.0,lng:56.0,cat:1,name:"Wadi Helo S Terraces",emirate:"Sharjah",period:"Pre-modern",acc:"moderate"},
  {id:"UAE-068",lat:25.1,lng:56.1,cat:1,name:"Wadi Shees Terraces",emirate:"Sharjah",period:"Unknown",acc:"moderate"},
  {id:"UAE-069",lat:25.1,lng:56.1,cat:2,name:"Wadi Shees Falaj",emirate:"Sharjah",period:"Islamic",acc:"moderate"},
  {id:"UAE-070",lat:25.3,lng:56.3,cat:4,name:"Wadi Wurayah Watchtower",emirate:"Fujairah",period:"Unknown",acc:"moderate"},
  {id:"UAE-071",lat:25.3,lng:56.3,cat:5,name:"Wadi Wurayah Petroglyphs",emirate:"Fujairah",period:"Pre-Islamic",acc:"moderate"},
  {id:"UAE-072",lat:25.3,lng:56.3,cat:3,name:"Wadi Wurayah Burials",emirate:"Fujairah",period:"Pre-Islamic",acc:"moderate"},
  {id:"UAE-073",lat:25.2,lng:56.2,cat:4,name:"Al Hayl Fort",emirate:"Fujairah",period:"18th c",acc:"high"},
  {id:"UAE-074",lat:25.1,lng:56.3,cat:4,name:"Al Bithnah Fort",emirate:"Fujairah",period:"Islamic",acc:"high"},
  {id:"UAE-075",lat:25.0,lng:56.0,cat:0,name:"Saruq Al Hadid",emirate:"Dubai",period:"Iron Age",acc:"high"},
  {id:"UAE-076",lat:25.4,lng:56.1,cat:1,name:"RAK Highland Terraces",emirate:"RAK",period:"Pre-modern",acc:"moderate"},
  {id:"UAE-077",lat:25.4,lng:56.1,cat:0,name:"Ghalilah Village Ruins",emirate:"RAK",period:"Islamic",acc:"moderate"},
  {id:"UAE-078",lat:25.4,lng:56.1,cat:4,name:"Ghalilah Watchtower",emirate:"RAK",period:"Islamic",acc:"moderate"},
  {id:"UAE-079",lat:25.2,lng:56.0,cat:0,name:"Digdaga Settlement",emirate:"RAK",period:"Islamic",acc:"moderate"},
  {id:"UAE-080",lat:25.3,lng:56.0,cat:2,name:"Al Hamraniyah Falaj",emirate:"RAK",period:"Iron Age–Islamic",acc:"moderate"},
  {id:"UAE-081",lat:25.2,lng:56.1,cat:5,name:"Masfout Rock Carvings",emirate:"Ajman",period:"Pre-Islamic",acc:"moderate"},
  {id:"UAE-082",lat:25.2,lng:56.1,cat:4,name:"Masfout Castle",emirate:"Ajman",period:"Islamic",acc:"moderate"},
  {id:"UAE-083",lat:25.1,lng:56.1,cat:2,name:"Wadi Helo Mid Falaj",emirate:"Sharjah",period:"Iron Age–Islamic",acc:"moderate"},
  {id:"UAE-084",lat:25.0,lng:56.2,cat:1,name:"Hajar E-Facing Terraces",emirate:"Sharjah",period:"Unknown",acc:"low"},
  {id:"UAE-085",lat:25.5,lng:56.0,cat:0,name:"Sha'am Coastal Ruins",emirate:"RAK",period:"Islamic",acc:"moderate"},
];

const CATS = {
  0:{name:"Settlement",icon:"🏛",color:"#E8A838",bg:"rgba(232,168,56,0.12)"},
  1:{name:"Terraces",icon:"🌾",color:"#6BBF59",bg:"rgba(107,191,89,0.12)"},
  2:{name:"Falaj",icon:"💧",color:"#4A9BD9",bg:"rgba(74,155,217,0.12)"},
  3:{name:"Tombs/Cairns",icon:"⬤",color:"#B07AA1",bg:"rgba(176,122,161,0.12)"},
  4:{name:"Fort/Tower",icon:"🏰",color:"#FF6B6B",bg:"rgba(248,107,107,0.12)"},
  5:{name:"Rock Art",icon:"✦",color:"#FFD93D",bg:"rgba(255,217,61,0.12)"},
};

const EMIRATES = ["All","Sharjah","RAK","Fujairah","Dubai","Abu Dhabi","Ajman"];
const ACC_COLORS = {exact:"#4ADE80",high:"#60A5FA",moderate:"#FBBF24",low:"#F87171"};

export default function SiteDatabase() {
  const [filterCat, setFilterCat] = useState(-1);
  const [filterEmirate, setFilterEmirate] = useState("All");
  const [filterAcc, setFilterAcc] = useState("all");
  const [selected, setSelected] = useState(null);
  const [searchTerm, setSearchTerm] = useState("");

  const filtered = useMemo(() => {
    return SITES.filter(s => {
      if (filterCat >= 0 && s.cat !== filterCat) return false;
      if (filterEmirate !== "All" && s.emirate !== filterEmirate) return false;
      if (filterAcc !== "all" && s.acc !== filterAcc) return false;
      if (searchTerm && !s.name.toLowerCase().includes(searchTerm.toLowerCase()) && !s.id.toLowerCase().includes(searchTerm.toLowerCase())) return false;
      return true;
    });
  }, [filterCat, filterEmirate, filterAcc, searchTerm]);

  const stats = useMemo(() => {
    const byCat = {};
    const byEmirate = {};
    const byAcc = {};
    SITES.forEach(s => {
      byCat[s.cat] = (byCat[s.cat]||0)+1;
      byEmirate[s.emirate] = (byEmirate[s.emirate]||0)+1;
      byAcc[s.acc] = (byAcc[s.acc]||0)+1;
    });
    return {byCat, byEmirate, byAcc};
  }, []);

  // Map projection (simple Mercator for this small area)
  const mapBounds = {south:24.0, north:25.8, west:55.6, east:56.5};
  const toX = lng => ((lng - mapBounds.west) / (mapBounds.east - mapBounds.west)) * 100;
  const toY = lat => ((mapBounds.north - lat) / (mapBounds.north - mapBounds.south)) * 100;

  const sel = selected ? SITES.find(s => s.id === selected) : null;

  return (
    <div style={{minHeight:"100vh",background:"#080C14",color:"#D4D4D8",fontFamily:"'IBM Plex Sans','Segoe UI',system-ui,sans-serif"}}>
      {/* Header */}
      <div style={{background:"linear-gradient(180deg,#111827,#080C14)",borderBottom:"1px solid rgba(255,255,255,0.06)",padding:"16px 24px",display:"flex",alignItems:"center",justifyContent:"space-between"}}>
        <div style={{display:"flex",alignItems:"center",gap:14}}>
          <div style={{width:38,height:38,borderRadius:8,background:"linear-gradient(135deg,#E8A838,#D97706)",display:"flex",alignItems:"center",justifyContent:"center",fontSize:20}}>🏔</div>
          <div>
            <div style={{fontSize:17,fontWeight:700,color:"#F5F5F5",letterSpacing:"-0.01em"}}>UAE ARCHAEOLOGICAL SITES DATABASE</div>
            <div style={{fontSize:11,color:"#71717A",letterSpacing:"0.04em"}}>85 VERIFIED SITES · 7 EMIRATES · HAJAR HERITAGE SURVEYOR v2.0</div>
          </div>
        </div>
        <div style={{display:"flex",gap:12,fontSize:11,color:"#71717A"}}>
          {Object.entries(stats.byCat).map(([k,v]) => (
            <span key={k} style={{color:CATS[k]?.color}}>{CATS[k]?.icon} {v}</span>
          ))}
        </div>
      </div>

      <div style={{display:"flex",height:"calc(100vh - 72px)"}}>
        {/* Map Panel */}
        <div style={{flex:1,position:"relative",background:"#0A0E17",overflow:"hidden"}}>
          {/* Topo grid background */}
          <svg style={{position:"absolute",inset:0,width:"100%",height:"100%",opacity:0.04}}>
            {Array.from({length:30},(_,i) => <line key={`h${i}`} x1="0" y1={`${i*3.33}%`} x2="100%" y2={`${i*3.33}%`} stroke="#E8A838" strokeWidth="0.5"/>)}
            {Array.from({length:30},(_,i) => <line key={`v${i}`} x1={`${i*3.33}%`} y1="0" x2={`${i*3.33}%`} y2="100%" stroke="#E8A838" strokeWidth="0.5"/>)}
          </svg>

          {/* AOI Rectangle */}
          <div style={{position:"absolute",left:`${toX(55.9)}%`,top:`${toY(25.6)}%`,width:`${toX(56.4)-toX(55.9)}%`,height:`${toY(24.9)-toY(25.6)}%`,border:"1px dashed rgba(232,168,56,0.3)",background:"rgba(232,168,56,0.03)",zIndex:1}}>
            <span style={{position:"absolute",top:-16,left:4,fontSize:9,color:"rgba(232,168,56,0.5)",whiteSpace:"nowrap"}}>HAJAR AOI</span>
          </div>

          {/* Site dots */}
          {filtered.map(s => {
            const x = toX(s.lng);
            const y = toY(s.lat);
            const cat = CATS[s.cat];
            const isSel = selected === s.id;
            return (
              <div key={s.id} onClick={() => setSelected(s.id)}
                style={{position:"absolute",left:`${x}%`,top:`${y}%`,transform:"translate(-50%,-50%)",zIndex:isSel?10:2,cursor:"pointer",transition:"all 0.15s"}}>
                <div style={{width:isSel?14:8,height:isSel?14:8,borderRadius:"50%",background:cat.color,boxShadow:isSel?`0 0 16px ${cat.color}60`:`0 0 6px ${cat.color}30`,border:isSel?`2px solid white`:"1px solid rgba(255,255,255,0.2)",transition:"all 0.15s"}}/>
                {isSel && <div style={{position:"absolute",top:-22,left:"50%",transform:"translateX(-50%)",fontSize:9,color:"#F5F5F5",whiteSpace:"nowrap",background:"rgba(0,0,0,0.8)",padding:"2px 6px",borderRadius:3}}>{s.name}</div>}
              </div>
            );
          })}

          {/* Legend */}
          <div style={{position:"absolute",bottom:16,left:16,background:"rgba(0,0,0,0.7)",borderRadius:8,padding:"10px 14px",fontSize:10,zIndex:5}}>
            {Object.entries(CATS).map(([k,v]) => (
              <div key={k} style={{display:"flex",alignItems:"center",gap:6,marginBottom:3,cursor:"pointer",opacity:filterCat===-1||filterCat===Number(k)?1:0.3}} onClick={() => setFilterCat(filterCat===Number(k)?-1:Number(k))}>
                <div style={{width:8,height:8,borderRadius:"50%",background:v.color}}/>
                <span style={{color:v.color}}>{v.name}</span>
              </div>
            ))}
          </div>

          {/* Count */}
          <div style={{position:"absolute",top:16,right:16,background:"rgba(0,0,0,0.6)",borderRadius:6,padding:"6px 12px",fontSize:11,color:"#A1A1AA",zIndex:5}}>
            {filtered.length} sites shown
          </div>
        </div>

        {/* Right Panel */}
        <div style={{width:380,borderLeft:"1px solid rgba(255,255,255,0.06)",display:"flex",flexDirection:"column"}}>
          {/* Filters */}
          <div style={{padding:"12px 14px",borderBottom:"1px solid rgba(255,255,255,0.04)",display:"flex",flexDirection:"column",gap:8}}>
            <input
              value={searchTerm}
              onChange={e => setSearchTerm(e.target.value)}
              placeholder="Search sites..."
              style={{width:"100%",background:"rgba(255,255,255,0.04)",border:"1px solid rgba(255,255,255,0.08)",borderRadius:6,padding:"7px 10px",color:"#D4D4D8",fontSize:12,boxSizing:"border-box"}}
            />
            <div style={{display:"flex",gap:6}}>
              <select value={filterEmirate} onChange={e => setFilterEmirate(e.target.value)}
                style={{flex:1,background:"rgba(255,255,255,0.04)",color:"#A1A1AA",border:"1px solid rgba(255,255,255,0.08)",borderRadius:5,padding:"5px 8px",fontSize:11}}>
                {EMIRATES.map(e => <option key={e} value={e}>{e}</option>)}
              </select>
              <select value={filterAcc} onChange={e => setFilterAcc(e.target.value)}
                style={{flex:1,background:"rgba(255,255,255,0.04)",color:"#A1A1AA",border:"1px solid rgba(255,255,255,0.08)",borderRadius:5,padding:"5px 8px",fontSize:11}}>
                <option value="all">All Accuracy</option>
                <option value="exact">Exact GPS</option>
                <option value="high">High</option>
                <option value="moderate">Moderate</option>
                <option value="low">Low</option>
              </select>
            </div>
          </div>

          {/* Site list */}
          <div style={{flex:1,overflowY:"auto",padding:8}}>
            {filtered.map(s => {
              const cat = CATS[s.cat];
              const isSel = selected === s.id;
              return (
                <div key={s.id} onClick={() => setSelected(s.id)}
                  style={{padding:"10px 12px",marginBottom:3,borderRadius:7,cursor:"pointer",
                    background:isSel?"rgba(232,168,56,0.08)":"rgba(255,255,255,0.015)",
                    border:isSel?"1px solid rgba(232,168,56,0.25)":"1px solid transparent",
                    transition:"all 0.12s"}}>
                  <div style={{display:"flex",justifyContent:"space-between",alignItems:"center"}}>
                    <div style={{display:"flex",gap:8,alignItems:"center",minWidth:0}}>
                      <span style={{fontSize:14,flexShrink:0}}>{cat.icon}</span>
                      <div style={{minWidth:0}}>
                        <div style={{fontSize:12,fontWeight:600,color:"#E5E5E5",whiteSpace:"nowrap",overflow:"hidden",textOverflow:"ellipsis"}}>{s.name}</div>
                        <div style={{fontSize:10,color:"#71717A",marginTop:1}}>{s.emirate} · {s.period}</div>
                      </div>
                    </div>
                    <span style={{fontSize:8,color:ACC_COLORS[s.acc],background:`${ACC_COLORS[s.acc]}15`,padding:"2px 6px",borderRadius:3,flexShrink:0,letterSpacing:"0.05em",fontWeight:600}}>{s.acc.toUpperCase()}</span>
                  </div>
                  <div style={{fontSize:9,color:"#52525B",fontFamily:"monospace",marginTop:4}}>{s.id} · {s.lat.toFixed(4)}°N {s.lng.toFixed(4)}°E</div>
                </div>
              );
            })}
          </div>

          {/* Detail */}
          {sel && (
            <div style={{borderTop:"1px solid rgba(255,255,255,0.06)",padding:16,background:"rgba(255,255,255,0.02)"}}>
              <div style={{fontSize:14,fontWeight:700,color:"#F5F5F5"}}>{sel.name}</div>
              <div style={{fontSize:11,color:"#71717A",marginTop:4}}>{sel.emirate} · {sel.period} · {CATS[sel.cat].name}</div>
              <div style={{fontSize:11,color:"#A1A1AA",fontFamily:"monospace",marginTop:8}}>
                {sel.lat.toFixed(6)}°N, {sel.lng.toFixed(6)}°E
              </div>
              <div style={{display:"flex",gap:8,marginTop:10}}>
                <a href={`https://www.google.com/maps/@${sel.lat},${sel.lng},18z/data=!3m1!1e1`} target="_blank" rel="noopener noreferrer"
                  style={{flex:1,padding:"8px 0",background:"rgba(232,168,56,0.1)",color:"#E8A838",border:"1px solid rgba(232,168,56,0.2)",borderRadius:6,fontSize:11,fontWeight:600,textAlign:"center",textDecoration:"none",cursor:"pointer"}}>
                  Open in Google Maps
                </a>
                <a href={`https://www.google.com/maps/@${sel.lat},${sel.lng},500m/data=!3m1!1e1`} target="_blank" rel="noopener noreferrer"
                  style={{flex:1,padding:"8px 0",background:"rgba(74,155,217,0.1)",color:"#4A9BD9",border:"1px solid rgba(74,155,217,0.2)",borderRadius:6,fontSize:11,fontWeight:600,textAlign:"center",textDecoration:"none",cursor:"pointer"}}>
                  Satellite View
                </a>
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
