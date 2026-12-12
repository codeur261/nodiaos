# Interactive login only: leave SSH commands and file transfers silent.
case $- in *i*) ;; *) return ;; esac
[ -t 1 ] || return
alias help='aide'
alias ll='ls -lah'
alias ..='cd ..'
PS1='IAOs \u:\w \$ '
case "$TERM" in
	''|dumb) ;;
	*) PS1='\[\033[1;36m\]IAOs\[\033[0m\] \u@\h \[\033[1;34m\]\w \[\033[1;31m\]\134(=)/\[\033[0m\] \$ ' ;;
esac
accueil
