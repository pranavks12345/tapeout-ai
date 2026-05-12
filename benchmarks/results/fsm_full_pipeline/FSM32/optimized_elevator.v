module elevator(s1, s2, s3, f1, f2, f3, u1, u2, u3, d1, d2, d3, clk, rst, ac, display, doorOpen);
    input s1, s2, s3, f1, f2, f3, u1, u2, u3, d1, d2, d3, clk, rst;
    output reg [1:0] ac;
    output reg [1:0] display;
    output reg doorOpen;

    reg [3:0] reg_f;
    reg [3:0] reg_u;
    reg [3:0] reg_d;
    reg [3:0] state;
    reg [3:0] next_state;

    // Synchronize button inputs to avoid metastability
    reg f1_sync, f2_sync, f3_sync;
    reg u1_sync, u2_sync, u3_sync;
    reg d1_sync, d2_sync, d3_sync;
    reg f1_prev, f2_prev, f3_prev;
    reg u1_prev, u2_prev, u3_prev;
    reg d1_prev, d2_prev, d3_prev;

    // Button synchronizers
    always @(posedge clk or posedge rst) begin
        if (rst) begin
            f1_sync <= 1'b0;
            f2_sync <= 1'b0;
            f3_sync <= 1'b0;
            u1_sync <= 1'b0;
            u2_sync <= 1'b0;
            u3_sync <= 1'b0;
            d1_sync <= 1'b0;
            d2_sync <= 1'b0;
            d3_sync <= 1'b0;
            f1_prev <= 1'b0;
            f2_prev <= 1'b0;
            f3_prev <= 1'b0;
            u1_prev <= 1'b0;
            u2_prev <= 1'b0;
            u3_prev <= 1'b0;
            d1_prev <= 1'b0;
            d2_prev <= 1'b0;
            d3_prev <= 1'b0;
        end else begin
            f1_sync <= f1;
            f2_sync <= f2;
            f3_sync <= f3;
            u1_sync <= u1;
            u2_sync <= u2;
            u3_sync <= u3;
            d1_sync <= d1;
            d2_sync <= d2;
            d3_sync <= d3;
            f1_prev <= f1_sync;
            f2_prev <= f2_sync;
            f3_prev <= f3_sync;
            u1_prev <= u1_sync;
            u2_prev <= u2_sync;
            u3_prev <= u3_sync;
            d1_prev <= d1_sync;
            d2_prev <= d2_sync;
            d3_prev <= d3_sync;
        end
    end

    // Button press detection and request registration
    always @(posedge clk or posedge rst) begin
        if (rst) begin
            reg_f <= 4'b0000;
            reg_u <= 4'b0000;
            reg_d <= 4'b0000;
        end else begin
            // Register floor button presses (positive edge detection)
            if (f1_sync && !f1_prev) reg_f[1] <= 1'b1;
            if (f2_sync && !f2_prev) reg_f[2] <= 1'b1;
            if (f3_sync && !f3_prev) reg_f[3] <= 1'b1;
            
            // Register up button presses
            if (u1_sync && !u1_prev) reg_u[1] <= 1'b1;
            if (u2_sync && !u2_prev) reg_u[2] <= 1'b1;
            if (u3_sync && !u3_prev) reg_u[3] <= 1'b1;
            
            // Register down button presses
            if (d1_sync && !d1_prev) reg_d[1] <= 1'b1;
            if (d2_sync && !d2_prev) reg_d[2] <= 1'b1;
            if (d3_sync && !d3_prev) reg_d[3] <= 1'b1;

            // Clear requests when served (from state machine)
            case (state)
                0: begin
                    if (reg_f[1] || reg_u[1] || reg_d[1]) begin
                        reg_f[1] <= 1'b0;
                        reg_u[1] <= 1'b0;
                        reg_d[1] <= 1'b0;
                    end
                end
                2: begin
                    if (reg_f[2] || reg_u[2]) begin
                        reg_u[2] <= 1'b0;
                        reg_f[2] <= 1'b0;
                        reg_d[2] <= 1'b0;
                    end
                end
                4: begin
                    reg_f[3] <= 1'b0;
                    reg_u[3] <= 1'b0;
                    reg_d[3] <= 1'b0;
                end
                6: begin
                    if (reg_f[2] || reg_d[2]) begin
                        reg_d[2] <= 1'b0;
                        reg_f[2] <= 1'b0;
                        reg_u[2] <= 1'b0;
                    end
                end
                7: begin
                    reg_f[1] <= 1'b0;
                    reg_u[1] <= 1'b0;
                    reg_d[1] <= 1'b0;
                end
            endcase
        end
    end

    // Combinational reg for next state
    always @(*) begin
        case (state)
            0: begin
                if (reg_f[2] || reg_f[3] || reg_d[2] || reg_d[3] || reg_u[2] || reg_u[3])
                    next_state = 1;
                else
                    next_state = 9;
            end
            
            1: begin
                if (s2) begin
                    if (reg_f[2] || reg_u[2])
                        next_state = 2;
                    else if (reg_f[3] || reg_u[3] || reg_d[3])
                        next_state = 3;
                    else if (reg_d[2])
                        next_state = 6;
                    else
                        next_state = 1;
                end else
                    next_state = 1;
            end

            2: begin
                if (reg_f[3] || reg_u[3] || reg_d[3])
                    next_state = 3;
                else
                    next_state = 11;
            end

            3: begin
                if (s3)
                    next_state = 4;
                else
                    next_state = 3;
            end

            4: begin
                if (reg_f[1] || reg_f[2] || reg_d[1] || reg_d[2] || reg_u[1] || reg_u[2])
                    next_state = 5;
                else
                    next_state = 10;
            end

            5: begin
                if (s2) begin
                    if (reg_f[2] || reg_d[2])
                        next_state = 6;
                    else if (reg_f[1] || reg_u[1] || reg_d[1])
                        next_state = 7;
                    else if (reg_u[2])
                        next_state = 2;
                    else
                        next_state = 5;
                end else
                    next_state = 5;
            end

            6: begin
                if (reg_f[1] || reg_u[1] || reg_d[1])
                    next_state = 7;
                else
                    next_state = 11;
            end

            7: begin
                if (s1)
                    next_state = 0;
                else
                    next_state = 7;
            end

            8: begin
                if (reg_d[2] || reg_u[2] || reg_f[2])
                    next_state = 11;
                else if (reg_f[1] || reg_u[1] || reg_d[1])
                    next_state = 7;
                else if (reg_f[3] || reg_u[3] || reg_d[3])
                    next_state = 3;
                else
                    next_state = 8;
            end

            9: begin
                if (reg_f[1] || reg_u[1] || reg_d[1])
                    next_state = 0;
                else if (reg_f[2] || reg_f[3] || reg_d[2] || reg_d[3] || reg_u[2] || reg_u[3])
                    next_state = 1;
                else
                    next_state = 9;
            end

            10: begin
                if (reg_f[3] || reg_u[3] || reg_d[3])
                    next_state = 4;
                else if (reg_f[1] || reg_f[2] || reg_d[1] || reg_d[2] || reg_u[1] || reg_u[2])
                    next_state = 5;
                else
                    next_state = 10;
            end

            11: begin
                if (reg_f[3] || reg_u[3] || reg_d[3])
                    next_state = 2;
                else if (reg_f[1] || reg_d[1] || reg_u[1])
                    next_state = 6;
                else
                    next_state = 8;
            end

            default: next_state = 9;
        endcase
    end

    // State and output registers
    always @(posedge clk or posedge rst) begin
        if (rst) begin
            state <= 4'd9;
            ac <= 2'b00;
            display <= 2'd1;
            doorOpen <= 1'b0;
        end else begin
            state <= next_state;
            
            case (next_state)
                0: begin
                    if (reg_f[2] || reg_f[3] || reg_d[2] || reg_d[3] || reg_u[2] || reg_u[3]) begin
                        ac <= 2'b10;
                        display <= 2'd1;
                        doorOpen <= 1'b0;
                    end else begin
                        ac <= 2'b00;
                        display <= 2'd1;
                        doorOpen <= 1'b1;
                    end
                end
                
                1: begin
                    ac <= 2'b10;
                    display <= 2'd1;
                    doorOpen <= 1'b0;
                end

                2: begin
                    if (reg_f[3] || reg_u[3] || reg_d[3]) begin
                        ac <= 2'b10;
                        display <= 2'd2;
                        doorOpen <= 1'b0;
                    end else begin
                        ac <= 2'b00;
                        display <= 2'd2;
                        doorOpen <= 1'b1;
                    end
                end

                3: begin
                    ac <= 2'b10;
                    display <= 2'd2;
                    doorOpen <= 1'b0;
                end

                4: begin
                    if (reg_f[1] || reg_f[2] || reg_d[1] || reg_d[2] || reg_u[1] || reg_u[2]) begin
                        ac <= 2'b01;
                        display <= 2'd3;
                        doorOpen <= 1'b0;
                    end else begin
                        ac <= 2'b00;
                        display <= 2'd3;
                        doorOpen <= 1'b1;
                    end
                end

                5: begin
                    ac <= 2'b01;
                    display <= 2'd3;
                    doorOpen <= 1'b0;
                end

                6: begin
                    if (reg_f[1] || reg_u[1] || reg_d[1]) begin
                        ac <= 2'b01;
                        display <= 2'd2;
                        doorOpen <= 1'b0;
                    end else begin
                        ac <= 2'b00;
                        display <= 2'd2;
                        doorOpen <= 1'b1;
                    end
                end

                7: begin
                    ac <= 2'b01;
                    display <= 2'd2;
                    doorOpen <= 1'b0;
                end

                8: begin
                    ac <= 2'b00;
                    display <= 2'd2;
                    doorOpen <= 1'b0;
                end

                9: begin
                    ac <= 2'b00;
                    display <= 2'd1;
                    doorOpen <= 1'b0;
                end

                10: begin
                    ac <= 2'b00;
                    display <= 2'd3;
                    doorOpen <= 1'b0;
                end

                11: begin
                    ac <= 2'b00;
                    display <= 2'd2;
                    doorOpen <= 1'b1;
                end

                default: begin
                    ac <= 2'b00;
                    display <= 2'd1;
                    doorOpen <= 1'b0;
                end
            endcase
        end
    end

endmodule