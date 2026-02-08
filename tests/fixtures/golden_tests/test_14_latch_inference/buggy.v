module decoder(
    input [1:0] sel,
    output reg [3:0] out
);
    always @(*) begin
        case(sel)                  // ERROR: Missing default case
            2'b00: out = 4'b0001;
            2'b01: out = 4'b0010;
            2'b10: out = 4'b0100;
            // Missing 2'b11 case causes latch
        endcase
    end
endmodule
