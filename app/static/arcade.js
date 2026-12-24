/* Add <script src="/arcade.js"></script> to a game, then call Arcade.score(number) when a round ends.
   The arcade page around the game asks for a name and saves the score. Safe to call when opened on its own. */
window.Arcade={score:function(n){if(window.parent!==window&&isFinite(n))window.parent.postMessage({type:'arcade:score',score:Number(n)},'*')}};
