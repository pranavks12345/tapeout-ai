module fsm_traffic(
    input clk,
    input rst,
    input sensor,
    output reg [1:0] light
);
    localparam RED = 2'b00;
    localparam GREEN = 2'b01;
    localparam YELLOW = 2'b10;

    reg [1:0] state;
    reg [1:0] next_state;
    reg [3:0] timer;

    always @(posedge clk) begin
        if (rst) begin
            state <= RED;
            timer <= 0;
        end else begin
            state <= next_state;
            timer <= timer + 1;
        end
    end

    always @(*) begin
        case (state)
            RED: begin
                if (timer == 4'd10)
                    next_state = GREEN;
                else
                    next_state = RED;
            end
            GREEN: begin
                if (timer == 4'd8 || sensor)
                    next_state = YELLOW;
                else
                    next_state = GREEN;
            end
            YELLOW: begin
                if (timer == 4'd3)
                    next_state = RED;
                else
                    next_state = YELLOW;
            end
        endcase
    end

    always @(posedge clk) begin
        if (rst)
            light = 2'b00;
        else
            light = state;
    end
endmodule
