% Tags every notehead in the SVG with data-n and writes a matching note list.
#(define pp-port (open-output-file "notes.tsv"))
#(define pp-count 0)

% an unset property (no tempo in the score yet) reads as 0
#(define (pp-num v)
   (cond ((ly:moment? v) (exact->inexact (ly:moment-main v)))
         ((number? v) (exact->inexact v))
         (else 0)))

#(define (pp-engraver context)
   (let ((heads '()) (ties '()))
     (make-engraver
      (acknowledgers
       ((note-head-interface engraver grob source)
        (let* ((ev (ly:grob-property grob 'cause))
               (p (ly:event-property ev 'pitch))
               (mom (ly:context-current-moment context))
               (score (ly:context-find context 'Score))
               (staff (ly:context-find context 'Staff)))
          (if (ly:pitch? p)
              (begin
                (set! pp-count (1+ pp-count))
                (ly:grob-set-property! grob 'output-attributes
                                       (list (cons "data-n" (number->string pp-count))))
                (set! heads
                      (cons (list grob pp-count
                                  (exact->inexact (ly:moment-main mom))
                                  (exact->inexact (ly:moment-grace mom))
                                  (ly:context-property score 'currentBarNumber)
                                  (pp-num (ly:context-property score 'measurePosition))
                                  (+ 60 (ly:pitch-semitones p))
                                  (ly:pitch-notename p)
                                  (inexact->exact (round (* 2 (ly:pitch-alteration p))))
                                  (+ 4 (ly:pitch-octave p))
                                  (ly:context-id staff)
                                  (* 4 (pp-num (ly:context-property score 'tempoWholesPerMinute))))
                            heads))))))
       ((tie-interface engraver grob source)
        (set! ties (cons grob ties))))
      ((finalize engraver)
       (let ((tied (map (lambda (t) (ly:spanner-bound t RIGHT)) ties)))
         (for-each
          (lambda (h)
            (for-each (lambda (v) (display v pp-port) (display "\t" pp-port)) (cdr h))
            (display (if (memq (car h) tied) 1 0) pp-port)
            (newline pp-port))
          (reverse heads))
         (force-output pp-port))))))
