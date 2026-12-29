/** Same bounds as app/playback.py: short replies, longer horror/suspense/outro. */
const SHORT_ACTIONS=new Set(["banter","answer_comment","comment_followup"]);

export function turnPauseMs(turn){
  if(turn?.dialogue_join_next)return 0;
  if(turn?.oral_delivery) return turn.oral_delivery.pause_ms;
  let pause=turn?.dialogue?.voice?.pause_after_ms||450;
  if(SHORT_ACTIONS.has(turn?.action))pause=Math.min(pause,280);
  if(turn?.genre==="horror"||turn?.interaction?.kind==="suspense_pause"||turn?.action==="outro")pause=Math.max(pause,650);
  return Math.max(100,Math.min(2000,pause));
}

// Start preparation during the intentional gap, not after it. A scene tail
// has already elapsed at endedAt. Transport/provider delays may still make
// speech late, but they must not trigger another full editorial pause.
export function handoffDeadline(endedAt,turn){
  return endedAt+Math.max(0,turnPauseMs(turn)-(turn?.sound_tail_ms||0));
}
export function remainingHandoffMs(deadline,now,launchLead=0){
  return Number.isFinite(deadline)?Math.max(0,deadline-now-launchLead):0;
}
