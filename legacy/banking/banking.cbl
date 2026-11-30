      *> ---------------------------------------------------------------
      *> BANKING.CBL  -  Legacy account transaction processor
      *> NECRO reference implementation. IMMUTABLE: do not edit to make
      *> a modern implementation pass. Protected by scripts/verify_reference.py
      *>
      *> I/O contract (see docs/io-contract.md):
      *>   stdin : one fixed-width IN-REC per line
      *>   stdout: one fixed-width OUT-REC per input line
      *>
      *> Operations: DEP deposit, WDR withdrawal, INT interest accrual
      *> Categories: S savings, C checking, P premium
      *> ---------------------------------------------------------------
       IDENTIFICATION DIVISION.
       PROGRAM-ID. BANKING.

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
           05 IN-CAT       PIC X(1).
           05 IN-BAL       PIC S9(9)V99 SIGN LEADING SEPARATE.
           05 IN-AMT       PIC 9(9)V99.
           05 IN-DAYS      PIC 9(3).

       WORKING-STORAGE SECTION.
       01  OUT-REC.
           05 OUT-STATUS   PIC X(2).
           05 OUT-REASON   PIC X(3).
           05 OUT-BAL      PIC S9(9)V99 SIGN LEADING SEPARATE.
           05 OUT-FEE      PIC 9(7)V99.
           05 OUT-INTEREST      PIC 9(9)V99.

       01  WS-EOF          PIC X VALUE "N".
       01  WS-LIMIT        PIC 9(9)V99.
       01  WS-FLOOR        PIC S9(9)V99.
       01  WS-FEE          PIC 9(7)V99.
       01  WS-RATE         PIC 9V9999.
       01  WS-INT          PIC 9(9)V99.
       01  WS-OVER         PIC 9(9)V99.
       01  WS-NEW          PIC S9(12)V99.
       01  WS-AFTER        PIC S9(12)V99.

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
           MOVE ZERO TO OUT-BAL OUT-FEE OUT-INTEREST
           IF IN-BAL IS NOT NUMERIC OR IN-AMT IS NOT NUMERIC
              OR IN-DAYS IS NOT NUMERIC
               MOVE "RJ" TO OUT-STATUS
               MOVE "R07" TO OUT-REASON
           ELSE
               MOVE IN-BAL TO OUT-BAL
               IF IN-CAT NOT = "S" AND IN-CAT NOT = "C"
                  AND IN-CAT NOT = "P"
                   MOVE "RJ" TO OUT-STATUS
                   MOVE "R09" TO OUT-REASON
               ELSE
                   EVALUATE IN-OP
                       WHEN "DEP" PERFORM DO-DEPOSIT
                       WHEN "WDR" PERFORM DO-WITHDRAW
                       WHEN "INT" PERFORM DO-INTEREST
                       WHEN OTHER
                           MOVE "RJ" TO OUT-STATUS
                           MOVE "R08" TO OUT-REASON
                   END-EVALUATE
               END-IF
           END-IF
           DISPLAY OUT-REC.

      *> Deposit: amount must be positive and within the per-category
      *> deposit limit; resulting balance must fit the field.
       DO-DEPOSIT.
           IF IN-AMT = 0
               MOVE "RJ" TO OUT-STATUS
               MOVE "R01" TO OUT-REASON
           ELSE
               EVALUATE IN-CAT
                   WHEN "P" MOVE 500000.00 TO WS-LIMIT
                   WHEN OTHER MOVE 50000.00 TO WS-LIMIT
               END-EVALUATE
               IF IN-AMT > WS-LIMIT
                   MOVE "RJ" TO OUT-STATUS
                   MOVE "R02" TO OUT-REASON
               ELSE
                   COMPUTE WS-NEW = IN-BAL + IN-AMT
                   IF WS-NEW > 999999999.99
                       MOVE "RJ" TO OUT-STATUS
                       MOVE "R05" TO OUT-REASON
                   ELSE
                       MOVE WS-NEW TO OUT-BAL
                   END-IF
               END-IF
           END-IF.

      *> Withdrawal: per-category limit, fees, overdraft floor.
      *>   S: no overdraft; 0.5% fee (rounded half-up) when amount > 1000.00
      *>   C: overdraft to -1000.00 (flat 35.00 fee when balance goes < 0)
      *>   P: overdraft to -5000.00 (0.25% fee on the overdrawn part)
       DO-WITHDRAW.
           IF IN-AMT = 0
               MOVE "RJ" TO OUT-STATUS
               MOVE "R01" TO OUT-REASON
           ELSE
               EVALUATE IN-CAT
                   WHEN "S" MOVE 5000.00 TO WS-LIMIT
                   WHEN "C" MOVE 10000.00 TO WS-LIMIT
                   WHEN "P" MOVE 50000.00 TO WS-LIMIT
               END-EVALUATE
               IF IN-AMT > WS-LIMIT
                   MOVE "RJ" TO OUT-STATUS
                   MOVE "R03" TO OUT-REASON
               ELSE
                   PERFORM COMPUTE-WITHDRAW-FEE
                   COMPUTE WS-NEW = IN-BAL - IN-AMT - WS-FEE
                   EVALUATE IN-CAT
                       WHEN "S" MOVE 0 TO WS-FLOOR
                       WHEN "C" MOVE -1000.00 TO WS-FLOOR
                       WHEN "P" MOVE -5000.00 TO WS-FLOOR
                   END-EVALUATE
                   IF WS-NEW < WS-FLOOR
                       MOVE "RJ" TO OUT-STATUS
                       MOVE "R04" TO OUT-REASON
                   ELSE
                       MOVE WS-NEW TO OUT-BAL
                       MOVE WS-FEE TO OUT-FEE
                   END-IF
               END-IF
           END-IF.

       COMPUTE-WITHDRAW-FEE.
           MOVE ZERO TO WS-FEE
           COMPUTE WS-AFTER = IN-BAL - IN-AMT
           EVALUATE IN-CAT
               WHEN "S"
                   IF IN-AMT > 1000.00
                       COMPUTE WS-FEE ROUNDED = IN-AMT * 0.005
                   END-IF
               WHEN "C"
                   IF WS-AFTER < 0
                       MOVE 35.00 TO WS-FEE
                   END-IF
               WHEN "P"
                   IF WS-AFTER < 0
                       COMPUTE WS-OVER = 0 - WS-AFTER
                       COMPUTE WS-FEE ROUNDED = WS-OVER * 0.0025
                   END-IF
           END-EVALUATE.

      *> Interest accrual for IN-DAYS days (max 366), simple interest,
      *> actual/365. Nothing accrues on zero or negative balances.
      *>   S: 2.50% below 10000.00, 3.25% at or above
      *>   C: 0.10%      P: 4.00%
       DO-INTEREST.
           IF IN-DAYS > 366
               MOVE "RJ" TO OUT-STATUS
               MOVE "R06" TO OUT-REASON
           ELSE
               IF IN-BAL > 0
                   EVALUATE IN-CAT
                       WHEN "S"
                           IF IN-BAL >= 10000.00
                               MOVE 0.0325 TO WS-RATE
                           ELSE
                               MOVE 0.0250 TO WS-RATE
                           END-IF
                       WHEN "C" MOVE 0.0010 TO WS-RATE
                       WHEN "P" MOVE 0.0400 TO WS-RATE
                   END-EVALUATE
                   COMPUTE WS-INT ROUNDED =
                       IN-BAL * WS-RATE * IN-DAYS / 365
                   COMPUTE WS-NEW = IN-BAL + WS-INT
                   IF WS-NEW > 999999999.99
                       MOVE "RJ" TO OUT-STATUS
                       MOVE "R05" TO OUT-REASON
                   ELSE
                       MOVE WS-NEW TO OUT-BAL
                       MOVE WS-INT TO OUT-INTEREST
                   END-IF
               END-IF
           END-IF.
