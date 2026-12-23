// The access key: from ?key= or typed here, remembered in the browser and used by both pages.
const $ = id => document.getElementById(id);
const KEY = 'karaoke-key';
const remembered = () => { try { return localStorage.getItem(KEY) || ''; } catch { return ''; } };
const remember = k => { try { localStorage.setItem(KEY, k); } catch { /* storage is turned off */ } };
const given = new URLSearchParams(location.search).get('key');
if (given) remember(given);
let key = given || remembered();
const headers = () => key ? {'X-API-Key': key} : {};
const query = () => key ? '?key=' + encodeURIComponent(key) : '';
function askForKey(wanted) {
  $('keyform').hidden = !wanted;
}
// `then` tries again with what was typed
function onKey(then) {
  $('keyform').onsubmit = e => {
    e.preventDefault();
    key = $('key').value;
    remember(key);
    if (given !== null) history.replaceState(null, '', location.pathname);  // it would come back on reload
    then();
  };
}
