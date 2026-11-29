const fs=require('fs');
const html=fs.readFileSync(__dirname+'/../src/game.html','utf8');
const code=html.match(/<script id="logic">([\s\S]*?)<\/script>/)[1];
const m={exports:{}}; new Function('module',code)(m); const L=m.exports;
console.log('cards',L.CARDS.length, Object.keys(L.CATS).map(c=>c+':'+L.CARDS.filter(k=>k.c===c).length).join(' '));
console.log('ages', Object.keys(L.AGES).map(g=>g+':'+L.CARDS.filter(k=>L.suits(k,[g])).length).join(' '),
  '| j+y+e:'+L.CARDS.filter(k=>L.suits(k,['j','y','e'])).length, '| all four:'+L.CARDS.filter(k=>L.suits(k,['k','j','y','e'])).length);
// every card: the microphone must be able to recognise the target and each forbidden word
let deaf=0;
L.CARDS.forEach(c=>{
  const tr=L.triggersFor(c,5), h=L.findHit(tr,L.tokens(c.t));
  if(!h||h.kind!=='target'){deaf++;console.log('TARGET NOT HEARD',c.c,c.t);}
  if(!/^[kjye]+$/.test(c.a)){deaf++;console.log('AGES',c.t,c.a);}
  c.w.forEach(w=>{ const g=L.findHit(tr,L.tokens(w));
    if(!g){deaf++;console.log('WORD NOT HEARD',c.c,c.t,'|',w);}
    else if(g.kind==='target'){deaf++;console.log('WORD HOLDS TARGET',c.c,c.t,'|',w);} });
});
console.log('cards that cannot be recognised',deaf);
if(deaf) process.exitCode=1;
// duplicates
const seen={}; L.CARDS.forEach(c=>{ if(seen[c.t]) console.log('DUP',c.t); seen[c.t]=1; if(c.w.length!==5) console.log('LEN',c.t,c.w.length); });
const card=t=>L.CARDS.find(c=>c.t===t);
const hit=(t,s,n=5)=>{const h=L.findHit(L.triggersFor(card(t),n),L.tokens(s)); return h?h.kind+':'+h.label:null;};
const cases=[
 ['Strand','Da liegt man im Urlaub rum','forbidden:Urlaub'],
 ['Strand','Da gibt es viele Strände','target:Strand'],
 ['Strand','Man liegt da am Wasser und baut Burgen',null],
 ['Strand','das ist sandig','forbidden:Sand'],
 ['Kühlschrank','ein kühl Schrank','target:Kühlschrank'],
 ['Zahnarzt','der schaut dir auf die Zähne','forbidden:Zahn'],
 ['Ampel','aus dem Grund bleibt man stehen',null],
 ['Ampel','wenn es grün wird','forbidden:grün'],
 ['Star Wars','das war ein Film im All',null],
 ['Star Wars','Star Wars!','target:Star Wars'],
 ['Der Herr der Ringe','die bringen den nach Mordor',null],
 ['Gruppenchat','vielleicht mit vielen Leuten',null],
 ['Klassenarbeit','dafür gibt es eine Note','forbidden:Note'],
 ['Zeugnis','da stehen deine Noten drin','forbidden:Noten'],
 ['Gewitter','es gibt Regeln',null],
 ['Gewitter','es regnet und blitzt','forbidden:Blitz'],
 ['Fußball'.length?'Elfmeter':'', 'beim Fussballspiel','forbidden:Fußball'],
 ['Controller','das ist halt so ein Ding',null],
 ['Feuerwehr','die fahren ein rotes Auto','forbidden:rot'],
 ['Feuerwehr','die essen Brot',null],
 ['Bubble Tea','mein Team trinkt das',null],
 ['Marathon','das sind 42 km','forbidden:42'],
 ['Pokémon','Pokemon','target:Pokémon'],
 ['Spider-Man','Spiderman','target:Spider-Man'],
 ['Minecraft','man baut mit Blöcken','forbidden:Block'],
 ['Strand','muschel',null, 3],
 // the target wins over a forbidden word that is part of it
 ['Zahnarzt','Zahnarzt!','target:Zahnarzt'],
 ['Zahnarzt','ist es der Zahn Arzt','target:Zahnarzt'],
 ['Zahnarzt','der hat einen Zahn gezogen','forbidden:Zahn'],
 ['Torwart','Torwart','target:Torwart'],
 ['Torwart','der steht im Tor','forbidden:Tor'],
 ['Taschenrechner','ein Taschenrechner','target:Taschenrechner'],
 ['Übernachtungsparty','Übernachtungsparty','target:Übernachtungsparty'],
 // what was spoken first decides
 ['Strand','im Urlaub am Strand','forbidden:Urlaub'],
 ['Strand','Strand wie im Urlaub','target:Strand'],
 ['Kühlschrank','Gefrier Fach','forbidden:Gefrierfach'],
 // short words only with an ending, not as the start of another word
 ['Zug','es gibt viele Züge','target:Zug'],
 ['Zug','du musst nur zugucken',null],
 ['Wal','der lebt nicht im Wald',null],
 ['Fan','die Fans jubeln','target:Fan'],
 ['Fan','man will den Ball fangen',null],
 // everyday words that only hold the stem
 ['Mathe','das ist ganz einfach',null],
 ['Mathe','ein Fach in der Schule','forbidden:Fach'],
 ['Tante','das ist nicht schwer',null],
 ['Tante','die hat eine Nichte','forbidden:Nichte'],
 ['Richter','ja richtig genau',null],
 ['Richter','der sitzt im Gericht','forbidden:Gericht'],
 ['Sahara','wie heißt das noch',null],
 ['Sahara','da ist es sehr heiß','forbidden:heiß'],
 ['Schal','die wollen den nicht tragen',null],
 ['Schal','der ist aus Wolle','forbidden:Wolle'],
 ['Schnee','das geht ganz schnell',null],
 ['Milch','ich weiß nicht wie ich das sagen soll',null],
 ['Milch','die ist weiß und flüssig','forbidden:weiß'],
 ['Mikrofon','das stimmt bestimmt',null],
 // small words of a long title do not count alone
 ['Mensch ärgere dich nicht','das mag ich nicht',null],
 ['Mensch ärgere dich nicht','Mensch ärgere dich nicht','target:Mensch ärgere dich nicht'],
 ['Mario Kart','nächste Karte bitte',null],
 ['Mario Kart','Mario Kart','target:Mario Kart'],
 ['Las Vegas','lass mal überlegen',null],
 ['Der weiße Hai','der weiße Hai','target:Der weiße Hai'],
];
let bad=0;
for(const [t,s,exp,n] of cases){ const got=hit(t,s,n||5); if(got!==exp){bad++; console.log('FAIL',t,'|',s,'| got',got,'exp',exp);} }
console.log('cases',cases.length,'failed',bad);
if(bad) process.exitCode=1;
// short / risky stems
const risky=[];
L.CARDS.forEach(c=>[c.t,...c.w].forEach(p=>L.patsFor(p).forEach(x=>{ if(x.stem&&x.stem.length<=4) risky.push(x.stem); })));
console.log('short stems:',[...new Set(risky)].sort().join(' '));
// collisions with everyday words
const common=`ich du er sie es wir ihr das der die und oder aber nicht kein keine ja nein doch mal halt eben so also dann wenn weil dass ob wie was wer wo wann warum welche dieser diese dieses ein eine einen mein dein sein unser haben hat hast habe hatte bin bist ist sind war waren warst wird werde werden wurde kann kannst können könnte muss müssen soll sollen will wollen darf mag möchte machen macht gemacht tun tut gehen geht gegangen kommen kommt gekommen sehen sieht gesehen geben gibt gegeben nehmen nimmt sagen sagt gesagt wissen weiß kennen kennst denken glaube finden findet stehen steht liegen liegt sitzen brauchen braucht benutzen benutzt heißen heißt nennt man jemand etwas nichts alles viele viel wenig mehr sehr ganz gar genau ungefähr vielleicht bestimmt eigentlich einfach wirklich natürlich richtig falsch gut schlecht groß klein alt neu jung lang kurz schnell langsam hoch tief stark schwach heute morgen gestern jetzt immer nie oft manchmal wieder schon noch nur auch zum zur im in an auf aus bei mit nach von vor über unter zwischen durch für gegen ohne um bis hier da dort oben unten links rechts vorne hinten drin draußen zurück weiter zusammen Ding Sache Teil Art Sorte Beispiel Gegenteil Wort Begriff Mensch Leute Person Kind Kinder Mann Frau Tag Jahr Zeit Uhr Mal Ort Platz Welt Land Stadt Haus Hause zuhause Schule Wasser Hand Kopf Anfang Ende Grund Frage Antwort Problem Zahl Farbe Tier Essen trinken spielen Spiel arbeiten Arbeit vergessen verstehen erklären beschreiben meinen bedeutet ähnlich anders gleich nächste erste letzte zweite eins zwei drei vier fünf sechs sieben acht neun zehn hundert tausend damit dafür darin daran dabei davon dazu woher wohin ok okay äh ähm hm naja quasi sozusagen irgendwie irgendwas irgendwo sowas gerade bitte danke hallo Alter krass digga bro nice cool lol Start starten Handy Team Punkt gehört gehören aufhören bringen springen Preis Reise werde Pferde stimmt Stimme laut leise locker brauchen Kleidung zurückgeben Automat Antworten nochmal weiter fertig Runde Karte`.split(/\s+/);
const col={};
L.CARDS.forEach(c=>[c.t,...c.w].forEach(p=>{ const pats=L.patsFor(p); common.forEach(w=>{ if(L.norm(w)===L.norm(p)) return; const h=L.findHit([{label:p,kind:'x',pats}],L.tokens(w)); if(h){ (col[p]=col[p]||new Set()).add(w); } }); }));
console.log('collisions:'); Object.keys(col).sort().forEach(k=>console.log('  '+k+' <- '+[...col[k]].join(', ')));

// who spoke: level comparison of the two devices
const series = (from, to, db) => { const out = []; for (let t = from; t <= to; t += 100) out.push({t, db}); return out; };
const levelCases = [
  ['explainer talks, team silent',        series(0, 2000, -28), series(10, 2000, -40), 2000, 0, 'explainer'],
  ['team shouts over quiet explainer',    series(0, 2000, -42), series(10, 2000, -27), 2000, 0, 'team'],
  ['both about equal',                    series(0, 2000, -30), series(10, 2000, -31), 2000, 0, 'unclear'],
  ['no samples from the table device',    series(0, 2000, -30), [],                    2000, 0, 'unknown'],
  ['table samples too old',               series(0, 2000, -30), series(0, 300, -30),   2000, 0, 'unknown'],
  ['offset turns a tie into explainer',   series(0, 2000, -30), series(10, 2000, -30), 2000, -6, 'explainer'],
  ['shout at the end wins over earlier talk',
     series(0, 2000, -30), series(10, 1400, -42).concat(series(1500, 2000, -18)), 2000, 0, 'team'],
];
let badLevels = 0;
for (const [name, game, table, now, offset, exp] of levelCases){
  const got = L.attribute(game, table, now, offset).who;
  if (got !== exp){ badLevels++; console.log('FAIL', name, '| got', got, 'exp', exp); }
}
const cal = L.calibrate(series(0, 4000, -30), series(20, 4000, -36), 500, 4000);
if (cal !== 6){ badLevels++; console.log('FAIL calibrate', cal); }
if (L.calibrate(series(0, 4000, -30), [], 500, 4000) !== null){ badLevels++; console.log('FAIL calibrate without table'); }
console.log('level cases', levelCases.length + 2, 'failed', badLevels);
if (badLevels) process.exitCode = 1;
