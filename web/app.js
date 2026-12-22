const $ = id => document.getElementById(id);
const editor = $('editor');
let games = [], editing = null;
const labels = {backlog:'Backlog',playing:'Playing',completed:'Completed',paused:'Paused'};
async function api(path,method='GET',data){
  const response = await fetch(path,{method,...(data?{headers:{'Content-Type':'application/json'},body:JSON.stringify(data)}:{})});
  const result=await response.json();
  if(!response.ok)throw Error(result.error||'Request failed');
  return result;
}
function node(tag,text,cls){
  const item=document.createElement(tag);if(text!=null)item.textContent=text;if(cls)item.className=cls;return item;
}
function render(){
  $('total').textContent=games.length;
  $('played').textContent=games.filter(g=>g.status==='completed').length;
  $('hours').textContent=games.reduce((n,g)=>n+g.hours,0).toLocaleString(undefined,{maximumFractionDigits:1});
  const term=$('search').value.toLowerCase(),state=$('filter').value;
  const entries=games.filter(g=>(!state||g.status===state)&&[g.title,g.platform].some(x=>x.toLowerCase().includes(term)));
  $('games').replaceChildren();
  $('empty').hidden=entries.length>0;
  $('empty').textContent=games.length?'No matching games.':'No games yet. Add your first title.';
  for(const game of entries){
    const li=node('li'),desc=node('div'),actions=node('div',null,'actions');
    desc.append(node('h3',game.title),node('p',game.platform+' · '+labels[game.status]+' · '+game.hours+' h'));
    const edit=node('button','Edit','secondary');edit.type='button';edit.addEventListener('click',()=>startEdit(game));
    const del=node('button','Remove','secondary');del.type='button';del.addEventListener('click',async()=>{
      if(!confirm('Remove '+game.title+' from your library?'))return;
      try{await api('/api/games/'+game.id,'DELETE',{version:game.version});if(editing?.id===game.id)reset();await load();notice('Game removed.');}catch(e){notice(e.message);}
    });
    actions.append(edit,del);li.append(desc,actions);$('games').append(li);
  }
}
function notice(text){$('notice').textContent=text;}
function reset(){editing=null;editor.reset();$('form-title').textContent='Add game';$('cancel').hidden=true;}
function startEdit(game){editing=game;for(const key of ['title','platform','status','hours'])editor.elements[key].value=game[key];$('form-title').textContent='Edit game';$('cancel').hidden=false;editor.elements.title.focus();}
async function load(){games=await api('/api/games');render();}
editor.addEventListener('submit',async e=>{
  e.preventDefault();
  const data=Object.fromEntries(new FormData(editor));data.hours=Number(data.hours);
  const active=editing;const button=editor.querySelector('[type=submit]');button.disabled=true;
  try{await api(active?'/api/games/'+active.id:'/api/games',active?'PUT':'POST',active?{...data,version:active.version}:data);reset();await load();notice('Game saved.');}
  catch(e){notice(e.message);}finally{button.disabled=false;}
});
$('cancel').addEventListener('click',reset);
$('search').addEventListener('input',render);$('filter').addEventListener('change',render);
load().catch(e=>notice(e.message));
