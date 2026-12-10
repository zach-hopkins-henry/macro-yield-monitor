      *-----------------------
       IDENTIFICATION DIVISION.
      *-----------------------
       PROGRAM-ID.    YIELDRPT.
       AUTHOR.        Zach Henry.
      *----------------------------------------------------------------*
      * FIXED-INCOME DURATION, CONVEXITY & DV01 SHOCK ENGINE (COMP-3)  *
      * Uses packed-decimal arithmetic for exact institutional pricing *
      *----------------------------------------------------------------*
       DATA DIVISION.
      *-------------
       WORKING-STORAGE SECTION.
       01  WS-CONTROL-FLAGS.
           05 WS-ERROR-FLAG           PIC X(1) VALUE "N".
              88 NO-ERROR-FOUND       VALUE "N".
              88 ERROR-FOUND          VALUE "Y".
           05 WS-ERROR-MSG            PIC X(80) VALUE SPACES.

       01  WS-CLI-ARGS.
           05  WS-ARG-LINE             PIC X(120) VALUE SPACES.
           05  WS-PAR-STR              PIC X(20) VALUE SPACES.
           05  WS-COUPON-STR           PIC X(20) VALUE SPACES.
           05  WS-YEARS-STR            PIC X(20) VALUE SPACES.
           05  WS-YIELD-STR            PIC X(20) VALUE SPACES.
           05  WS-SHOCK-STR            PIC X(20) VALUE SPACES.

       01  WS-BOND-INPUTS.
           05  WS-PAR-VALUE            PIC S9(11)V99 COMP-3 VALUE 0.
           05  WS-COUPON-RATE-PCT      PIC S9(3)V9(4) COMP-3 VALUE 0.
           05  WS-MATURITY-YEARS       PIC 9(3) COMP-3 VALUE 0.
           05  WS-BASE-YIELD-PCT       PIC S9(3)V9(4) COMP-3 VALUE 0.
           05  WS-SHOCK-BPS            PIC S9(5) COMP-3 VALUE 0.

       01  WS-SCHEDULE-WORK.
           05  WS-TOTAL-PERIODS        PIC 9(4) COMP-3 VALUE 0.
           05  WS-PERIOD               PIC 9(4) COMP-3 VALUE 0.
           05  WS-TIME-YEARS           PIC S9(5)V9(6) COMP-3 VALUE 0.
           05  WS-PERIOD-COUPON        PIC S9(11)V9(6) COMP-3 VALUE 0.
           05  WS-CASHFLOW             PIC S9(11)V9(6) COMP-3 VALUE 0.

       01  WS-PRICING-ACCUMULATORS.
           05  WS-YIELD-DEC            PIC S9(3)V9(8) COMP-3 VALUE 0.
           05  WS-SEMI-YIELD           PIC S9(3)V9(8) COMP-3 VALUE 0.
           05  WS-DISCOUNT-FACTOR      PIC S9(5)V9(10) COMP-3 VALUE 1.
           05  WS-PV-CF                PIC S9(13)V9(6) COMP-3 VALUE 0.
           05  WS-BASE-PRICE           PIC S9(13)V9(6) COMP-3 VALUE 0.
           05  WS-WEIGHTED-TIME-SUM    PIC S9(15)V9(6) COMP-3 VALUE 0.
           05  WS-CONVEXITY-SUM        PIC S9(17)V9(6) COMP-3 VALUE 0.

       01  WS-RISK-METRICS.
           05  WS-MACAULAY-DUR         PIC S9(5)V9(4) COMP-3 VALUE 0.
           05  WS-MODIFIED-DUR         PIC S9(5)V9(4) COMP-3 VALUE 0.
           05  WS-CONVEXITY            PIC S9(7)V9(4) COMP-3 VALUE 0.
           05  WS-DV01                 PIC S9(11)V9(4) COMP-3 VALUE 0.
           05  WS-SHOCKED-YIELD-PCT    PIC S9(3)V9(4) COMP-3 VALUE 0.
           05  WS-SHOCKED-PRICE        PIC S9(13)V9(6) COMP-3 VALUE 0.
           05  WS-EXACT-PNL            PIC S9(13)V9(2) COMP-3 VALUE 0.
           05  WS-PNL-PCT              PIC S9(5)V9(4) COMP-3 VALUE 0.

       01  WS-FORMATTED-OUTPUT.
           05  WS-OUT-BASE-PRICE       PIC -(11)9.99.
           05  WS-OUT-SHOCK-PRICE      PIC -(11)9.99.
           05  WS-OUT-PNL              PIC -(11)9.99.
           05  WS-OUT-PNL-PCT          PIC -(4)9.9999.
           05  WS-OUT-MAC-DUR          PIC -(4)9.9999.
           05  WS-OUT-MOD-DUR          PIC -(4)9.9999.
           05  WS-OUT-CONVEXITY        PIC -(6)9.9999.
           05  WS-OUT-DV01             PIC -(9)9.99.

      *------------------
       PROCEDURE DIVISION.
      *------------------
       0000-MAIN-LOGIC.
           PERFORM 1000-INITIALIZE-INPUTS
           IF NO-ERROR-FOUND
              PERFORM 2000-COMPUTE-BASE-METRICS
           END-IF
           IF NO-ERROR-FOUND
              PERFORM 3000-COMPUTE-SHOCK-SCENARIO
           END-IF
           IF NO-ERROR-FOUND
              PERFORM 4000-DISPLAY-RESULTS
           ELSE
              PERFORM 8000-HANDLE-ERROR
           END-IF
           PERFORM 9000-CLOSE-SESSION
           STOP RUN.

       1000-INITIALIZE-INPUTS.
           MOVE 0 TO RETURN-CODE
           ACCEPT WS-ARG-LINE FROM COMMAND-LINE
           UNSTRING WS-ARG-LINE DELIMITED BY ALL SPACES
              INTO WS-PAR-STR
                 WS-COUPON-STR
                 WS-YEARS-STR
                 WS-YIELD-STR
                 WS-SHOCK-STR
           END-UNSTRING

           COMPUTE WS-PAR-VALUE = FUNCTION NUMVAL(WS-PAR-STR)
           COMPUTE WS-COUPON-RATE-PCT = FUNCTION NUMVAL(WS-COUPON-STR)
           COMPUTE WS-MATURITY-YEARS = FUNCTION NUMVAL(WS-YEARS-STR)
           COMPUTE WS-BASE-YIELD-PCT = FUNCTION NUMVAL(WS-YIELD-STR)
           COMPUTE WS-SHOCK-BPS = FUNCTION NUMVAL(WS-SHOCK-STR)

           IF WS-PAR-VALUE <= 0
              MOVE 1000000.00 TO WS-PAR-VALUE
           END-IF
           IF WS-MATURITY-YEARS <= 0
              MOVE 10 TO WS-MATURITY-YEARS
           END-IF
           IF WS-MATURITY-YEARS > 100
              SET ERROR-FOUND TO TRUE
              MOVE "MATURITY YEARS EXCEEDS MAXIMUM LIMIT (100)"
                 TO WS-ERROR-MSG
           END-IF
           IF WS-BASE-YIELD-PCT < 0 OR WS-COUPON-RATE-PCT < 0
              SET ERROR-FOUND TO TRUE
              MOVE "NEGATIVE COUPON OR BASE YIELD NOT PERMITTED"
                 TO WS-ERROR-MSG
           END-IF.

       2000-COMPUTE-BASE-METRICS.
           COMPUTE WS-TOTAL-PERIODS = WS-MATURITY-YEARS * 2
           COMPUTE WS-PERIOD-COUPON =
              WS-PAR-VALUE * (WS-COUPON-RATE-PCT / 100) / 2

           MOVE WS-BASE-YIELD-PCT TO WS-SHOCKED-YIELD-PCT
           PERFORM 2100-PRICE-BOND-AT-YIELD

           IF NO-ERROR-FOUND
              MOVE WS-SHOCKED-PRICE TO WS-BASE-PRICE
              IF WS-BASE-PRICE <= 0
                 SET ERROR-FOUND TO TRUE
                 MOVE "COMPUTED BASE BOND PRICE IS ZERO OR NEGATIVE"
                    TO WS-ERROR-MSG
              ELSE
                 COMPUTE WS-MACAULAY-DUR =
                    WS-WEIGHTED-TIME-SUM / WS-BASE-PRICE
                 COMPUTE WS-YIELD-DEC = WS-BASE-YIELD-PCT / 100
                 COMPUTE WS-MODIFIED-DUR =
                    WS-MACAULAY-DUR / (1 + (WS-YIELD-DEC / 2))
                 COMPUTE WS-CONVEXITY =
                    WS-CONVEXITY-SUM /
                    (WS-BASE-PRICE * ((1 + (WS-YIELD-DEC / 2)) ** 2))
                 COMPUTE WS-DV01 =
                    (WS-MODIFIED-DUR * WS-BASE-PRICE) / 10000
              END-IF
           END-IF.

       2100-PRICE-BOND-AT-YIELD.
           MOVE 0 TO WS-SHOCKED-PRICE
           MOVE 0 TO WS-WEIGHTED-TIME-SUM
           MOVE 0 TO WS-CONVEXITY-SUM
           MOVE 1 TO WS-DISCOUNT-FACTOR
           COMPUTE WS-SEMI-YIELD = (WS-SHOCKED-YIELD-PCT / 100) / 2

           PERFORM VARYING WS-PERIOD FROM 1 BY 1
              UNTIL WS-PERIOD > WS-TOTAL-PERIODS OR ERROR-FOUND
              COMPUTE WS-DISCOUNT-FACTOR =
                 WS-DISCOUNT-FACTOR * (1 + WS-SEMI-YIELD)
                 ON SIZE ERROR
                    SET ERROR-FOUND TO TRUE
                    MOVE "DISCOUNT FACTOR OVERFLOW IN PRICING LOOP"
                       TO WS-ERROR-MSG
              END-COMPUTE

              IF NO-ERROR-FOUND
                 MOVE WS-PERIOD-COUPON TO WS-CASHFLOW
                 IF WS-PERIOD = WS-TOTAL-PERIODS
                    ADD WS-PAR-VALUE TO WS-CASHFLOW
                 END-IF
                 COMPUTE WS-PV-CF = WS-CASHFLOW / WS-DISCOUNT-FACTOR
                 ADD WS-PV-CF TO WS-SHOCKED-PRICE
                 COMPUTE WS-TIME-YEARS = WS-PERIOD / 2
                 COMPUTE WS-WEIGHTED-TIME-SUM =
                    WS-WEIGHTED-TIME-SUM + (WS-PV-CF * WS-TIME-YEARS)
                 COMPUTE WS-CONVEXITY-SUM =
                    WS-CONVEXITY-SUM +
                    (WS-PV-CF * WS-TIME-YEARS * (WS-TIME-YEARS + 0.5))
              END-IF
           END-PERFORM.

       3000-COMPUTE-SHOCK-SCENARIO.
           COMPUTE WS-SHOCKED-YIELD-PCT =
              WS-BASE-YIELD-PCT + (WS-SHOCK-BPS / 100)
           IF WS-SHOCKED-YIELD-PCT < 0
              MOVE 0 TO WS-SHOCKED-YIELD-PCT
           END-IF

           PERFORM 2100-PRICE-BOND-AT-YIELD

           IF NO-ERROR-FOUND
              COMPUTE WS-EXACT-PNL ROUNDED =
                 WS-SHOCKED-PRICE - WS-BASE-PRICE
              COMPUTE WS-PNL-PCT ROUNDED =
                 (WS-EXACT-PNL / WS-BASE-PRICE) * 100
           END-IF.

       4000-DISPLAY-RESULTS.
           MOVE WS-BASE-PRICE TO WS-OUT-BASE-PRICE
           MOVE WS-SHOCKED-PRICE TO WS-OUT-SHOCK-PRICE
           MOVE WS-EXACT-PNL TO WS-OUT-PNL
           MOVE WS-PNL-PCT TO WS-OUT-PNL-PCT
           MOVE WS-MACAULAY-DUR TO WS-OUT-MAC-DUR
           MOVE WS-MODIFIED-DUR TO WS-OUT-MOD-DUR
           MOVE WS-CONVEXITY TO WS-OUT-CONVEXITY
           MOVE WS-DV01 TO WS-OUT-DV01

           DISPLAY "BASE_PRICE=" FUNCTION TRIM(WS-OUT-BASE-PRICE)
           DISPLAY "SHOCK_PRICE=" FUNCTION TRIM(WS-OUT-SHOCK-PRICE)
           DISPLAY "EXACT_PNL=" FUNCTION TRIM(WS-OUT-PNL)
           DISPLAY "PNL_PCT=" FUNCTION TRIM(WS-OUT-PNL-PCT)
           DISPLAY "MAC_DUR=" FUNCTION TRIM(WS-OUT-MAC-DUR)
           DISPLAY "MOD_DUR=" FUNCTION TRIM(WS-OUT-MOD-DUR)
           DISPLAY "CONVEXITY=" FUNCTION TRIM(WS-OUT-CONVEXITY)
           DISPLAY "DV01=" FUNCTION TRIM(WS-OUT-DV01).

       8000-HANDLE-ERROR.
           MOVE 8 TO RETURN-CODE
           DISPLAY "ERROR=" FUNCTION TRIM(WS-ERROR-MSG).

       9000-CLOSE-SESSION.
           INITIALIZE WS-BOND-INPUTS
           INITIALIZE WS-PRICING-ACCUMULATORS
           INITIALIZE WS-RISK-METRICS.
           