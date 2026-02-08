module memory(
    input [2:0] addr,
    input [7:0] data_in,
    input we,
    output [7:0] data_out
);
    reg [7:0] mem [0:7];
    
    assign data_out = mem[addr];   // FIXED: Use addr directly
    
    always @(*) begin
        if (we)
            mem[addr] = data_in;   // FIXED: Use addr directly
    end
endmodule
