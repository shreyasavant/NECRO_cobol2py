      *> ---------------------------------------------------------------
      *> INVENTORY.CBL - Legacy warehouse inventory transaction processor
      *> NECRO reference implementation. IMMUTABLE.
      *>
      *> stdin : one fixed-width IN-REC per line
      *> stdout: one fixed-width OUT-REC per input line
      *>
      *> Operations: ADJ stock adjustment (signed quantity)
      *>             ORD customer order (availability, discount, backorder)
      *>             XFR warehouse transfer to a destination warehouse
      *> ---------------------------------------------------------------
       IDENTIFICATION DIVISION.
       PROGRAM-ID. INVENTORY.

       ENVIRONMENT DIVISION.
       INPUT-OUTPUT SECTION.
       FILE-CONTROL.
           SELECT IN-FILE ASSIGN TO KEYBOARD
               ORGANIZATION IS LINE SEQUENTIAL.

       DATA DIVISION.
       FILE SECTION.
       FD  IN-FILE.
       01  IN-REC.
           05 IN-OP        PIC X(3).
           05 IN-ONHAND    PIC 9(7).
           05 IN-RESERVED  PIC 9(7).
           05 IN-QTY       PIC S9(7) SIGN LEADING SEPARATE.
           05 IN-REORDER   PIC 9(7).
           05 IN-PRICE     PIC 9(5)V99.
           05 IN-DEST      PIC 9(7).

       WORKING-STORAGE SECTION.
       01  OUT-REC.
           05 OUT-STATUS        PIC X(2).
           05 OUT-REASON        PIC X(3).
           05 OUT-NEW-ONHAND    PIC 9(7).
           05 OUT-FILLED        PIC 9(7).
           05 OUT-BACKORDER     PIC 9(7).
           05 OUT-REORDER-FLAG  PIC X(1).
           05 OUT-DISC-PCT      PIC 9(2).
           05 OUT-TOTAL         PIC 9(9)V99.
           05 OUT-DEST-ONHAND   PIC 9(7).

       01  WS-EOF          PIC X VALUE "N".
       01  WS-AVAIL        PIC 9(7).
       01  WS-NEW          PIC S9(9).
       01  WS-QTY-ABS      PIC 9(7).
       01  WS-FILLED       PIC 9(7).
       01  WS-BACK         PIC 9(7).
       01  WS-DISC         PIC 9(2).
       01  WS-TOTAL        PIC 9(9)V99.

       PROCEDURE DIVISION.
       MAIN-PARA.
           OPEN INPUT IN-FILE
           PERFORM UNTIL WS-EOF = "Y"
               READ IN-FILE
                   AT END MOVE "Y" TO WS-EOF
                   NOT AT END PERFORM PROCESS-REC
               END-READ
           END-PERFORM
           CLOSE IN-FILE
           STOP RUN.

       PROCESS-REC.
           MOVE "OK" TO OUT-STATUS
           MOVE SPACES TO OUT-REASON
           MOVE ZERO TO OUT-NEW-ONHAND OUT-FILLED OUT-BACKORDER
           MOVE "N" TO OUT-REORDER-FLAG
           MOVE ZERO TO OUT-DISC-PCT OUT-TOTAL OUT-DEST-ONHAND
           IF IN-ONHAND IS NOT NUMERIC OR IN-RESERVED IS NOT NUMERIC
              OR IN-QTY IS NOT NUMERIC OR IN-REORDER IS NOT NUMERIC
              OR IN-PRICE IS NOT NUMERIC OR IN-DEST IS NOT NUMERIC
               MOVE "RJ" TO OUT-STATUS
               MOVE "R07" TO OUT-REASON
           ELSE
               MOVE IN-ONHAND TO OUT-NEW-ONHAND
               MOVE IN-DEST TO OUT-DEST-ONHAND
               EVALUATE IN-OP
                   WHEN "ADJ" PERFORM DO-ADJUST
                   WHEN "ORD" PERFORM DO-ORDER
                   WHEN "XFR" PERFORM DO-TRANSFER
                   WHEN OTHER
                       MOVE "RJ" TO OUT-STATUS
                       MOVE "R08" TO OUT-REASON
               END-EVALUATE
           END-IF
           DISPLAY OUT-REC.

      *> Adjustment: result may not be negative (R04), may not exceed
      *> 9999999 (R05) and may not fall below reserved stock (R06).
       DO-ADJUST.
           COMPUTE WS-NEW = IN-ONHAND + IN-QTY
           IF WS-NEW < 0
               MOVE "RJ" TO OUT-STATUS
               MOVE "R04" TO OUT-REASON
           ELSE
               IF WS-NEW > 9999999
                   MOVE "RJ" TO OUT-STATUS
                   MOVE "R05" TO OUT-REASON
               ELSE
                   IF WS-NEW < IN-RESERVED
                       MOVE "RJ" TO OUT-STATUS
                       MOVE "R06" TO OUT-REASON
                   ELSE
                       MOVE WS-NEW TO OUT-NEW-ONHAND
                       PERFORM SET-REORDER-FLAG
                   END-IF
               END-IF
           END-IF.

      *> Order: positive quantity; available = onhand - reserved;
      *> unfilled remainder is backordered up to 500 units (R03).
      *> Volume discount on ordered quantity: >=100 10%, >=50 5%, >=20 2%.
      *> Total = filled * price * (100 - discount) / 100, rounded.
       DO-ORDER.
           IF IN-QTY <= 0
               MOVE "RJ" TO OUT-STATUS
               MOVE "R01" TO OUT-REASON
           ELSE
               MOVE IN-QTY TO WS-QTY-ABS
               IF IN-ONHAND > IN-RESERVED
                   COMPUTE WS-AVAIL = IN-ONHAND - IN-RESERVED
               ELSE
                   MOVE 0 TO WS-AVAIL
               END-IF
               IF WS-QTY-ABS > WS-AVAIL
                   MOVE WS-AVAIL TO WS-FILLED
                   COMPUTE WS-BACK = WS-QTY-ABS - WS-AVAIL
               ELSE
                   MOVE WS-QTY-ABS TO WS-FILLED
                   MOVE 0 TO WS-BACK
               END-IF
               IF WS-BACK > 500
                   MOVE "RJ" TO OUT-STATUS
                   MOVE "R03" TO OUT-REASON
               ELSE
                   EVALUATE TRUE
                       WHEN WS-QTY-ABS >= 100 MOVE 10 TO WS-DISC
                       WHEN WS-QTY-ABS >= 50  MOVE 5 TO WS-DISC
                       WHEN WS-QTY-ABS >= 20  MOVE 2 TO WS-DISC
                       WHEN OTHER             MOVE 0 TO WS-DISC
                   END-EVALUATE
                   COMPUTE WS-TOTAL ROUNDED =
                       WS-FILLED * IN-PRICE * (100 - WS-DISC) / 100
                   COMPUTE WS-NEW = IN-ONHAND - WS-FILLED
                   MOVE WS-NEW TO OUT-NEW-ONHAND
                   MOVE WS-FILLED TO OUT-FILLED
                   MOVE WS-BACK TO OUT-BACKORDER
                   MOVE WS-DISC TO OUT-DISC-PCT
                   MOVE WS-TOTAL TO OUT-TOTAL
                   PERFORM SET-REORDER-FLAG
               END-IF
           END-IF.

      *> Transfer: positive quantity within available stock (R06);
      *> destination may not exceed 9999999 (R05).
       DO-TRANSFER.
           IF IN-QTY <= 0
               MOVE "RJ" TO OUT-STATUS
               MOVE "R01" TO OUT-REASON
           ELSE
               MOVE IN-QTY TO WS-QTY-ABS
               IF IN-ONHAND > IN-RESERVED
                   COMPUTE WS-AVAIL = IN-ONHAND - IN-RESERVED
               ELSE
                   MOVE 0 TO WS-AVAIL
               END-IF
               IF WS-QTY-ABS > WS-AVAIL
                   MOVE "RJ" TO OUT-STATUS
                   MOVE "R06" TO OUT-REASON
               ELSE
                   COMPUTE WS-NEW = IN-DEST + WS-QTY-ABS
                   IF WS-NEW > 9999999
                       MOVE "RJ" TO OUT-STATUS
                       MOVE "R05" TO OUT-REASON
                   ELSE
                       COMPUTE OUT-NEW-ONHAND = IN-ONHAND - WS-QTY-ABS
                       MOVE WS-NEW TO OUT-DEST-ONHAND
                       MOVE WS-QTY-ABS TO OUT-FILLED
                       PERFORM SET-REORDER-FLAG
                   END-IF
               END-IF
           END-IF.

       SET-REORDER-FLAG.
           IF OUT-NEW-ONHAND <= IN-REORDER
               MOVE "Y" TO OUT-REORDER-FLAG
           ELSE
               MOVE "N" TO OUT-REORDER-FLAG
           END-IF.
