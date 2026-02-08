module uart_tx(
    input clk,
    input [7:0] data,
    input start,
    output tx
);
    reg [3:0] state;
    reg [7:0] shift_reg;
    reg tx_reg;
    
    assign tx = tx_reg;
    
    always @(posedge clk) begin
        case(state)
            0: if (start) begin
                shift_reg = data;  // Blocking
                state = 1;         // Blocking
            end
            // Missing other states
        endcase
    end
endmodule
